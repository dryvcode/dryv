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

impl Table {
    fn column(&self, name: &str) -> Result<&Column> {
        self.columns
            .iter()
            .find(|column| column.name == name)
            .ok_or_else(|| invalid(format!("{} has no column {name}", self.name)))
    }

    fn select(&self) -> String {
        let columns: Vec<_> = self.columns.iter().map(|column| quote(column.name)).collect();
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
        self.primary_key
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
    let mut object = Map::new();
    for (index, column) in table.columns.iter().enumerate() {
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
        object.insert(column.field.to_owned(), value);
    }
    for field in table.empty_lists {
        object.insert((*field).to_owned(), Value::Array(Vec::new()));
    }
    Ok(serde_json::from_value(Value::Object(object))?)
}

/// The columns present in `value`, with their SQL values.
fn values<T: Serialize>(table: &Table, value: &T) -> Result<Vec<(&'static str, SqlValue)>> {
    let object = serde_json::to_value(value)?;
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
            names.iter().map(|name| quote(name)).collect::<Vec<_>>().join(", "),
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

/// Rows in primary key order.
pub fn list<T: DeserializeOwned>(
    connection: &Connection,
    table: &Table,
    limit: u32,
    offset: u32,
) -> Result<Vec<T>> {
    let order: Vec<_> = table.primary_key.iter().map(|name| quote(name)).collect();
    let sql = format!("{} ORDER BY {} LIMIT ? OFFSET ?", table.select(), order.join(", "));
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
