//! Table descriptions and the row mapping every repository shares.
//!
//! Rows are mapped through the serde form of the contract types, so their constraints are
//! checked again when a row is read.

use rusqlite::types::{Value as SqlValue, ValueRef};
use rusqlite::{params_from_iter, Connection, Row};
use serde::de::{DeserializeOwned, Error as _};
use serde::Serialize;
use serde_json::{Map, Value};

use crate::{Error, Result};
pub mod page;
pub mod projection;

/// How a column stores its value.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Text,
    Integer,
    Real,
    Boolean,
    Json,
}

#[derive(Debug)]
pub struct Column {
    pub name: &'static str,
    /// Name of the field in the serde form of the type.
    pub field: &'static str,
    pub kind: Kind,
    /// The field may be left out of the value.
    pub optional: bool,
    pub not_null: bool,
    /// The default as an SQL literal.
    pub default: Option<&'static str>,
    /// The column name this one replaces.
    pub renamed_from: Option<&'static str>,
}

#[derive(Debug)]
pub struct Index {
    pub name: &'static str,
    pub sql: &'static str,
}

/// A rule enforced by a trigger.
#[derive(Debug)]
pub struct Trigger {
    pub name: &'static str,
    pub sql: &'static str,
    /// Selects whether rows that already exist break the rule.
    pub violation: &'static str,
}

#[derive(Debug)]
pub struct Table {
    pub name: &'static str,
    /// The table name this one replaces.
    pub renamed_from: Option<&'static str>,
    /// Everything after the table name in `CREATE TABLE`.
    pub body: &'static str,
    pub columns: &'static [Column],
    pub primary_key: &'static [&'static str],
    pub indexes: &'static [Index],
    pub triggers: &'static [Trigger],
    /// Required list fields that are inverse relations and therefore have no column.
    pub empty_lists: &'static [&'static str],
}

/// Traversal in the declared primary key order or its reverse.
#[derive(Clone, Copy, Debug)]
pub enum Direction {
    Forward,
    Reverse,
}

/// Column identities are supplied only by generated repositories.
pub(crate) struct Lookup {
    pub(crate) by: &'static [&'static str],
    pub(crate) order: &'static [&'static str],
    pub(crate) deleted: Option<&'static str>,
}

impl Lookup {
    pub(crate) fn sql(&self, table: &Table, direction: Direction, anchored: bool) -> String {
        let (op, order) = match direction {
            Direction::Forward => (">", "ASC"),
            Direction::Reverse => ("<", "DESC"),
        };
        let keys: Vec<_> = self.order.iter().map(|name| quote(name)).collect();
        let mut terms: Vec<_> = self
            .by
            .iter()
            .map(|name| format!("{} IS ?", quote(name)))
            .collect();
        if let Some(deleted) = self.deleted {
            terms.push(format!("{} IS NULL", quote(deleted)));
        }
        if anchored {
            if keys.is_empty() {
                terms.push("0".into());
            } else {
                let fields = keys.join(", ");
                let params = vec!["?"; keys.len()].join(", ");
                terms.push(format!("({fields}) {op} ({params})"));
            }
        }
        let mut sql = table.select();
        if !terms.is_empty() {
            sql.push_str(&format!(" WHERE {}", terms.join(" AND ")));
        }
        if !keys.is_empty() {
            let orders: Vec<_> = keys.iter().map(|name| format!("{name} {order}")).collect();
            sql.push_str(&format!(" ORDER BY {}", orders.join(", ")));
        }
        sql.push_str(" LIMIT ?");
        sql
    }

    pub(crate) fn seek<T: DeserializeOwned>(
        &self,
        connection: &Connection,
        table: &Table,
        filters: &[Value],
        after: Option<&[Value]>,
        direction: Direction,
        limit: std::num::NonZeroU32,
    ) -> Result<Vec<T>> {
        if filters.len() != self.by.len() {
            return Err(invalid("Expected a complete lookup filter".into()));
        }
        let mut params = table.values(self.by, filters)?;
        if let Some(key) = after {
            if key.len() != self.order.len() || key.iter().any(Value::is_null) {
                return Err(invalid("Expected a complete non-null seek key".into()));
            }
            params.extend(table.values(self.order, key)?);
        }
        params.push(SqlValue::Integer(i64::from(limit.get())));
        let mut statement = connection.prepare(&self.sql(table, direction, after.is_some()))?;
        let mut rows = statement.query(params_from_iter(params))?;
        let mut items = Vec::new();
        while let Some(row) = rows.next()? {
            items.push(from_row(table, row)?);
        }
        Ok(items)
    }
}

impl Table {
    fn primary(&self) -> Lookup {
        Lookup {
            by: &[],
            order: self.primary_key,
            deleted: None,
        }
    }

    /// Expose the same parameterized statement for query plan inspection.
    pub fn seek_sql(&self, direction: Direction, anchored: bool) -> String {
        self.primary().sql(self, direction, anchored)
    }

    fn column(&self, name: &str) -> Result<&Column> {
        self.columns
            .iter()
            .find(|column| column.name == name)
            .ok_or_else(|| invalid(format!("{} has no column {name}", self.name)))
    }

    fn select(&self) -> String {
        let columns: Vec<_> = self
            .columns
            .iter()
            .map(|column| quote(column.name))
            .collect();
        format!("SELECT {} FROM {}", columns.join(", "), quote(self.name))
    }

    fn where_key(&self) -> String {
        let terms: Vec<_> = self
            .primary_key
            .iter()
            .map(|name| format!("{} = ?", quote(name)))
            .collect();
        format!(" WHERE {}", terms.join(" AND "))
    }

    fn key_values(&self, key: &[Value]) -> Result<Vec<SqlValue>> {
        self.values(self.primary_key, key)
    }

    fn values(&self, names: &[&str], key: &[Value]) -> Result<Vec<SqlValue>> {
        names
            .iter()
            .zip(key)
            .map(|(name, value)| to_sql(self.column(name)?.kind, value))
            .collect()
    }
}

pub(crate) fn quote(identifier: &str) -> String {
    format!("\"{}\"", identifier.replace('"', "\"\""))
}

fn invalid(message: String) -> Error {
    Error::Value(serde_json::Error::custom(message))
}

fn to_sql(kind: Kind, value: &Value) -> Result<SqlValue> {
    Ok(match (kind, value) {
        (_, Value::Null) => SqlValue::Null,
        (Kind::Json, value) => SqlValue::Text(serde_json::to_string(value)?),
        (_, Value::Bool(value)) => SqlValue::Integer(i64::from(*value)),
        (Kind::Real, Value::Number(number)) => match number.as_f64() {
            Some(number) => SqlValue::Real(number),
            None => return Err(invalid(format!("{number} is not a real number"))),
        },
        (_, Value::Number(number)) => match number.as_i64() {
            Some(number) => SqlValue::Integer(number),
            None => return Err(invalid(format!("{number} does not fit an SQLite integer"))),
        },
        (_, Value::String(value)) => SqlValue::Text(value.clone()),
        (_, value) => SqlValue::Text(serde_json::to_string(value)?),
    })
}

fn from_row<T: DeserializeOwned>(table: &Table, row: &Row<'_>) -> Result<T> {
    let mut object = project_values(
        row,
        table.columns.iter().map(|column| (column, column.field)),
    )?;
    for field in table.empty_lists {
        object.insert((*field).to_owned(), Value::Array(Vec::new()));
    }
    Ok(serde_json::from_value(Value::Object(object))?)
}

/// The columns present in `value`, with their SQL values.
pub(crate) fn parameter(value: &impl Serialize) -> Result<Value> {
    Ok(serde_json::to_value(value)?)
}

fn values<T: Serialize>(table: &Table, value: &T) -> Result<Vec<(&'static str, SqlValue)>> {
    let object = parameter(value)?;
    table
        .columns
        .iter()
        .filter_map(|column| object.get(column.field).map(|value| (column, value)))
        .map(|(column, value)| Ok((column.name, to_sql(column.kind, value)?)))
        .collect()
}

/// Inserts a row. A field that is left out takes the column default.
pub fn insert<T: Serialize>(connection: &Connection, table: &Table, value: &T) -> Result<()> {
    let (names, parameters): (Vec<_>, Vec<_>) = values(table, value)?.into_iter().unzip();
    let sql = if names.is_empty() {
        format!("INSERT INTO {} DEFAULT VALUES", quote(table.name))
    } else {
        format!(
            "INSERT INTO {} ({}) VALUES ({})",
            quote(table.name),
            names
                .iter()
                .map(|name| quote(name))
                .collect::<Vec<_>>()
                .join(", "),
            vec!["?"; names.len()].join(", ")
        )
    };
    connection.execute(&sql, params_from_iter(parameters))?;
    Ok(())
}

pub fn get<T: DeserializeOwned>(
    connection: &Connection,
    table: &Table,
    key: &[Value],
) -> Result<Option<T>> {
    let sql = table.select() + &table.where_key();
    let mut statement = connection.prepare(&sql)?;
    let mut rows = statement.query(params_from_iter(table.key_values(key)?))?;
    rows.next()?.map(|row| from_row(table, row)).transpose()
}

/// Page by a complete, exclusive key on the caller's connection.
pub fn seek<T: DeserializeOwned>(
    connection: &Connection,
    table: &Table,
    after: Option<&[Value]>,
    direction: Direction,
    limit: std::num::NonZeroU32,
) -> Result<Vec<T>> {
    table
        .primary()
        .seek(connection, table, &[], after, direction, limit)
}

/// Rows in primary key order.
pub fn list<T: DeserializeOwned>(
    connection: &Connection,
    table: &Table,
    limit: u32,
    offset: u32,
) -> Result<Vec<T>> {
    let order: Vec<_> = table.primary_key.iter().map(|name| quote(name)).collect();
    let sql = format!(
        "{} ORDER BY {} LIMIT ? OFFSET ?",
        table.select(),
        order.join(", ")
    );
    let mut statement = connection.prepare(&sql)?;
    let mut rows = statement.query([limit, offset])?;
    let mut items = Vec::new();
    while let Some(row) = rows.next()? {
        items.push(from_row(table, row)?);
    }
    Ok(items)
}

/// Replaces every non-key column of the row with the same key. Returns whether it existed.
pub fn update<T: Serialize>(connection: &Connection, table: &Table, value: &T) -> Result<bool> {
    let mut present = values(table, value)?;
    let mut key = Vec::new();
    for name in table.primary_key {
        let position = present
            .iter()
            .position(|(column, _)| column == name)
            .ok_or_else(|| invalid(format!("missing primary key {name}")))?;
        key.push(present.remove(position).1);
    }
    let mut assignments = Vec::new();
    let mut parameters = Vec::new();
    for column in table.columns {
        if table.primary_key.contains(&column.name) {
            continue;
        }
        let value = present.iter().find(|(name, _)| *name == column.name);
        assignments.push(format!("{} = ?", quote(column.name)));
        parameters.push(value.map_or(SqlValue::Null, |(_, value)| value.clone()));
    }
    if assignments.is_empty() {
        // A table of key columns only: writing the key to itself reports whether the row exists.
        let first = quote(table.primary_key[0]);
        assignments.push(format!("{first} = {first}"));
    }
    parameters.extend(key);
    let sql = format!(
        "UPDATE {} SET {}{}",
        quote(table.name),
        assignments.join(", "),
        table.where_key()
    );
    Ok(connection.execute(&sql, params_from_iter(parameters))? > 0)
}

/// Returns whether a row was deleted.
pub fn delete(connection: &Connection, table: &Table, key: &[Value]) -> Result<bool> {
    let sql = format!("DELETE FROM {}{}", quote(table.name), table.where_key());
    Ok(connection.execute(&sql, params_from_iter(table.key_values(key)?))? > 0)
}

fn project_values<'a>(
    row: &Row<'_>,
    fields: impl Iterator<Item = (&'a Column, &'a str)>,
) -> Result<Map<String, Value>> {
    let mut object = Map::new();
    for (index, (column, alias)) in fields.enumerate() {
        let value = match row.get_ref(index)? {
            ValueRef::Null if column.optional => continue,
            ValueRef::Null => Value::Null,
            ValueRef::Integer(value) if column.kind == Kind::Boolean => Value::Bool(value != 0),
            ValueRef::Integer(value) => value.into(),
            ValueRef::Real(value) => value.into(),
            ValueRef::Text(_) if column.kind == Kind::Json => {
                serde_json::from_str(&row.get::<_, String>(index)?)?
            }
            ValueRef::Text(_) => Value::String(row.get(index)?),
            ValueRef::Blob(_) => return Err(invalid(format!("{} holds a blob", column.name))),
        };
        object.insert(alias.to_owned(), value);
    }
    Ok(object)
}

impl Table {
    fn field(&self, name: &str) -> Result<&Column> {
        self.columns
            .iter()
            .find(|c| c.field == name)
            .ok_or(Error::Contract)
    }
    fn filters(
        &self,
        input: &Value,
        terms: &[(&str, Filter<'_>)],
        params: &mut Vec<SqlValue>,
    ) -> Result<String> {
        let mut filters = Vec::new();
        for &(field, term) in terms {
            let column = self.field(field)?;
            let key = match term {
                Filter::Empty(empty) => {
                    filters.push(format!(
                        "{} IS {}NULL",
                        quote(column.name),
                        if empty { "" } else { "NOT " }
                    ));
                    continue;
                }
                Filter::Input(key) => key,
            };
            let value = input
                .get(key)
                .filter(|v| !v.is_null())
                .ok_or(Error::Contract)?;
            params.push(to_sql(column.kind, value)?);
            filters.push(format!("{} = ?", quote(column.name)));
        }
        Ok(if filters.is_empty() {
            String::new()
        } else {
            format!(" WHERE {}", filters.join(" AND "))
        })
    }
}

/// Project only the selected columns. Names come from the generated contract, values are bound.
pub fn project<T: DeserializeOwned>(
    connection: &Connection,
    table: &Table,
    select: projection::Projection<'_>,
    input: &Value,
    filters: &[(&str, Filter<'_>)],
    order: &[(&str, bool)],
    most: u32,
) -> Result<Vec<T>> {
    let columns = select
        .fields
        .iter()
        .map(|&(field, alias)| Ok((table.field(field)?, alias)))
        .collect::<Result<Vec<_>>>()?;
    let mut expressions = columns
        .iter()
        .map(|(column, _)| quote(column.name))
        .collect::<Vec<_>>();
    for relation in select.relations {
        expressions.push(relation.sql(table)?);
    }
    let mut sql = format!(
        "SELECT {} FROM {} AS parent",
        expressions.join(", "),
        quote(table.name)
    );
    let mut params = Vec::new();
    sql.push_str(&table.filters(input, filters, &mut params)?);
    let mut sort = Vec::new();
    for &(name, descending) in order {
        sort.push(format!(
            "{} {} NULLS LAST",
            quote(table.field(name)?.name),
            if descending { "DESC" } else { "ASC" }
        ));
    }
    if !sort.is_empty() {
        sql.push_str(&format!(" ORDER BY {}", sort.join(", ")));
    }
    sql.push_str(" LIMIT ?");
    params.push(SqlValue::Integer(most.into()));
    let mut statement = connection.prepare(&sql)?;
    let mut rows = statement.query(params_from_iter(params))?;
    let mut values = Vec::new();
    while let Some(row) = rows.next()? {
        let mut object = project_values(row, columns.iter().copied())?;
        for (offset, relation) in select.relations.iter().enumerate() {
            relation.decode(row, columns.len() + offset, &mut object)?;
        }
        values.push(serde_json::from_value(Value::Object(object))?);
    }
    Ok(values)
}

#[derive(Clone, Copy)]
pub enum Filter<'a> {
    Input(&'a str),
    Empty(bool),
}

pub enum Assignment<'a> {
    NowMillis,
    Input(&'a str),
    Increment(i64),
}

/// A guarded write is a single statement. Any unexpected cardinality rolls back.
pub fn change(
    connection: &mut Connection,
    table: &Table,
    input: &Value,
    selectors: &[(&str, Filter<'_>)],
    assignments: &[(&str, Assignment<'_>)],
    allow_missing: bool,
    batch: Option<&str>,
) -> Result<()> {
    let tx = connection.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
    if let Some(name) = batch {
        let keys = input
            .get(name)
            .and_then(Value::as_array)
            .filter(|keys| !keys.is_empty())
            .ok_or(Error::InvalidBatch)?;
        let mut ordered = std::collections::BTreeMap::new();
        for key in keys {
            if ordered.insert(serde_json::to_vec(key)?, key).is_some() {
                return Err(Error::InvalidBatch);
            }
        }
        let mut row = input.clone();
        for key in ordered.into_values() {
            row[name] = key.clone();
            change_one(&tx, table, &row, selectors, assignments, false)?;
        }
    } else {
        change_one(&tx, table, input, selectors, assignments, allow_missing)?;
    }
    Ok(tx.commit()?)
}

fn change_one(
    tx: &Connection,
    table: &Table,
    input: &Value,
    selectors: &[(&str, Filter<'_>)],
    assignments: &[(&str, Assignment<'_>)],
    allow_missing: bool,
) -> Result<()> {
    if selectors.is_empty() {
        return Err(Error::Contract);
    }
    let mut params = Vec::new();
    let mut updates = Vec::new();
    for (field, assignment) in assignments {
        let column = table.field(field)?;
        let name = quote(column.name);
        match assignment {
            Assignment::Input(key) => {
                let Some(value) = input.get(*key) else {
                    continue;
                };
                params.push(to_sql(column.kind, value)?);
                updates.push(format!("{name} = ?"));
            }
            Assignment::NowMillis => {
                updates.push(format!("{name} = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"))
            }
            Assignment::Increment(n) => {
                params.push(SqlValue::Integer(*n));
                updates.push(format!("{name} = {name} + ?"));
            }
        }
    }
    let target = quote(table.name);
    let select = table.filters(input, selectors, &mut params)?;
    let affected = if !assignments.is_empty() && updates.is_empty() {
        tx.query_row(
            &format!("SELECT count(*) FROM {target}{select}"),
            params_from_iter(params),
            |row| row.get::<_, i64>(0).map(|n| n as usize),
        )?
    } else {
        let sql = if assignments.is_empty() {
            format!("DELETE FROM {target}{select}")
        } else {
            format!("UPDATE {target} SET {}{select}", updates.join(", "))
        };
        tx.execute(&sql, params_from_iter(params))?
    };
    match affected {
        0 if !allow_missing => Err(Error::Missing),
        0 | 1 => Ok(()),
        _ => Err(Error::Contract),
    }
}

/// Insert or resolve exactly one declared conflict target in a single SQLite statement.
pub fn create(
    connection: &Connection,
    table: &Table,
    input: &Value,
    fields: &[(&str, &str)],
    keys: &[&str],
    updates: &[&str],
) -> Result<()> {
    let mut columns = Vec::new();
    let mut params = Vec::new();
    for &(name, key) in fields {
        if let Some(value) = input.get(key) {
            let column = table.field(name)?;
            columns.push(quote(column.name));
            params.push(to_sql(column.kind, value)?);
        }
    }
    if columns.is_empty() {
        return Err(Error::Contract);
    }
    let mut sql = format!(
        "INSERT INTO {} ({}) VALUES ({})",
        quote(table.name),
        columns.join(", "),
        vec!["?"; params.len()].join(", ")
    );
    if !keys.is_empty() {
        let column = |name: &&str| -> Result<String> {
            let name = quote(table.field(name)?.name);
            if !columns.contains(&name) {
                return Err(Error::Contract);
            }
            Ok(name)
        };
        let target = keys.iter().map(column).collect::<Result<Vec<_>>>()?;
        sql.push_str(&format!(" ON CONFLICT ({}) DO ", target.join(", ")));
        if updates.is_empty() {
            sql.push_str("NOTHING");
        } else {
            let set = updates
                .iter()
                .map(column)
                .map(|name| name.map(|n| format!("{n} = excluded.{n}")))
                .collect::<Result<Vec<_>>>()?;
            sql.push_str(&format!("UPDATE SET {}", set.join(", ")));
        }
    }
    connection.execute(&sql, params_from_iter(params))?;
    Ok(())
}
