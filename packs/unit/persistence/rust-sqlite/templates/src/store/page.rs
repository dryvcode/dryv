//! Connection-local, bounded continuation state. No storage keys travel on the wire.
use super::{
    params_from_iter, project_values, quote, to_sql, Connection, DeserializeOwned, Error, Result,
    SqlValue, Table, Value,
};
use rusqlite::OptionalExtension;

pub struct Page<'a> {
    pub operation: &'a str,
    pub caller: &'a str,
    pub limit: &'a str,
    pub maximum: u32,
    pub default: Option<u32>,
    pub after: &'a str,
    pub rows: &'a str,
    pub next: &'a str,
}

impl Page<'_> {
    pub fn read<T: DeserializeOwned>(
        &self,
        connection: &Connection,
        table: &Table,
        select: &[(&str, &str)],
        mut input: Value,
        filters: &[(&str, super::Filter<'_>)],
        order: &[(&str, bool)],
    ) -> Result<T> {
        let args = input.as_object_mut().ok_or(Error::Contract)?;
        let limit = match args.remove(self.limit) {
            Some(v) => v.as_u64().and_then(|v| u32::try_from(v).ok()),
            None => self.default,
        }
        .filter(|n| (1..=self.maximum).contains(n))
        .ok_or(Error::Cursor)?;
        let after = args.remove(self.after);
        // The authored page size can change. Every other input and authority must match.
        let binding = serde_json::to_string(&(self.operation, self.caller, &input))?;
        connection.execute_batch("CREATE TEMP TABLE IF NOT EXISTS dryv_continuations(
            id INTEGER PRIMARY KEY, token TEXT UNIQUE NOT NULL, binding TEXT NOT NULL, anchor TEXT NOT NULL
        )")?;
        let mut params = Vec::new();
        let mut predicate = table.filters(&input, filters, &mut params)?;
        let keys = order
            .iter()
            .map(|&(name, desc)| Ok((table.field(name)?, desc)))
            .collect::<Result<Vec<_>>>()?;
        if keys.is_empty() {
            return Err(Error::Contract);
        }
        if let Some(token) = after {
            let anchor: String = connection
                .query_row(
                    "SELECT anchor FROM temp.dryv_continuations WHERE token=? AND binding=?",
                    (token.as_str().ok_or(Error::Cursor)?, &binding),
                    |row| row.get(0),
                )
                .optional()?
                .ok_or(Error::Cursor)?;
            let anchor: Vec<Value> = serde_json::from_str(&anchor)?;
            if anchor.len() != keys.len() {
                return Err(Error::Cursor);
            }
            let mut alternatives = Vec::new();
            let mut equal = Vec::new();
            for ((column, desc), value) in keys.iter().zip(anchor) {
                let name = quote(column.name);
                params.push(to_sql(column.kind, &value)?);
                let slot = format!("?{}", params.len());
                let mut term = equal.clone();
                let cmp = if *desc { "<" } else { ">" };
                term.push(format!(
                    "({slot} IS NOT NULL AND ({name} IS NULL OR {name} {cmp} {slot}))"
                ));
                alternatives.push(term.join(" AND "));
                equal.push(format!("{name} IS {slot}"));
            }
            predicate.push_str(if predicate.is_empty() {
                " WHERE ("
            } else {
                " AND ("
            });
            predicate.push_str(&alternatives.join(" OR "));
            predicate.push(')');
        }
        let selected = select
            .iter()
            .map(|&(field, alias)| Ok((table.field(field)?, alias)))
            .collect::<Result<Vec<_>>>()?;
        let fields = selected
            .iter()
            .map(|(column, _)| quote(column.name))
            .chain(keys.iter().map(|(column, _)| quote(column.name)))
            .collect::<Vec<_>>()
            .join(",");
        let sort = keys
            .iter()
            .map(|(column, desc)| {
                format!(
                    "{} {} NULLS LAST",
                    quote(column.name),
                    if *desc { "DESC" } else { "ASC" }
                )
            })
            .collect::<Vec<_>>()
            .join(",");
        let sql = format!(
            "SELECT {fields} FROM {}{predicate} ORDER BY {sort} LIMIT ?",
            quote(table.name)
        );
        params.push(SqlValue::Integer(i64::from(limit) + 1));
        let mut stmt = connection.prepare(&sql)?;
        let mut cursor = stmt.query(params_from_iter(params))?;
        let mut rows = Vec::new();
        let mut result = serde_json::Map::new();
        let mut anchor = Vec::<Value>::new();
        while let Some(row) = cursor.next()? {
            if rows.len() == limit as usize {
                let token: String = connection.query_row(
                    "INSERT INTO temp.dryv_continuations(token,binding,anchor) VALUES(lower(hex(randomblob(24))),?,?) RETURNING token",
                    (&binding, serde_json::to_string(&anchor)?), |row| row.get(0)
                )?;
                connection.execute(
                    "DELETE FROM temp.dryv_continuations WHERE id <= last_insert_rowid()-1024",
                    [],
                )?;
                result.insert(self.next.to_owned(), Value::String(token));
                break;
            }
            rows.push(Value::Object(project_values(
                row,
                selected.iter().copied(),
            )?));
            if rows.len() == limit as usize {
                for offset in 0..keys.len() {
                    let value = row.get::<_, SqlValue>(selected.len() + offset)?;
                    anchor.push(match value {
                        SqlValue::Null => Value::Null,
                        SqlValue::Integer(n) => n.into(),
                        SqlValue::Real(n) if n.is_finite() => n.into(),
                        SqlValue::Text(s) => s.into(),
                        _ => return Err(Error::Contract),
                    });
                }
            }
        }
        result.insert(self.rows.to_owned(), Value::Array(rows));
        Ok(serde_json::from_value(Value::Object(result))?)
    }
}
