//! Correlated child projections preserve the root limit and share one SQLite snapshot.
use super::{quote, Error, Kind, Map, Result, Row, Table, Value};

pub struct Projection<'a> {
    pub fields: &'a [(&'a str, &'a str)],
    pub relations: &'a [Relation<'a>],
}

pub struct Relation<'a> {
    pub table: &'a Table,
    pub source: &'a str,
    pub target: &'a str,
    pub alias: &'a str,
    pub select: Select<'a>,
}

pub enum Select<'a> {
    Count,
    Exists,
    Children {
        fields: &'a [(&'a str, &'a str)],
        order: &'a [(&'a str, bool)],
    },
}

impl Relation<'_> {
    pub(super) fn sql(&self, root: &Table) -> Result<String> {
        let from = format!(
            "FROM {} AS child WHERE child.{} = parent.{}",
            quote(self.table.name),
            quote(self.table.field(self.target)?.name),
            quote(root.field(self.source)?.name)
        );
        Ok(match &self.select {
            Select::Count => format!("(SELECT count(*) {from})"),
            Select::Exists => format!("EXISTS(SELECT 1 {from})"),
            Select::Children { fields, order } => {
                let mut args = Vec::new();
                for &(field, alias) in *fields {
                    let column = self.table.field(field)?;
                    let value = format!("child.{}", quote(column.name));
                    args.push(format!("'{}'", alias.replace('\'', "''")));
                    args.push(match column.kind {
                        Kind::Boolean => format!("json(CASE {value} WHEN 0 THEN 'false' WHEN 1 THEN 'true' ELSE 'null' END)"),
                        Kind::Json => format!("json({value})"),
                        _ => value,
                    });
                }
                let mut sort = Vec::new();
                for &(field, desc) in *order {
                    sort.push(format!(
                        "child.{} {} NULLS LAST",
                        quote(self.table.field(field)?.name),
                        if desc { "DESC" } else { "ASC" }
                    ));
                }
                if args.is_empty() || sort.is_empty() {
                    return Err(Error::Contract);
                }
                format!("(SELECT json_group_array(json(payload)) FROM (SELECT json_object({}) AS payload {from} ORDER BY {}))",args.join(","), sort.join(","))
            }
        })
    }

    pub(super) fn decode(
        &self,
        row: &Row<'_>,
        index: usize,
        object: &mut Map<String, Value>,
    ) -> Result<()> {
        let value = match self.select {
            Select::Count => row.get::<_, i64>(index)?.into(),
            Select::Exists => row.get::<_, bool>(index)?.into(),
            Select::Children { .. } => serde_json::from_str(&row.get::<_, String>(index)?)?,
        };
        object.insert(self.alias.to_owned(), value);
        Ok(())
    }
}
