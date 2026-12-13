//! Brings an existing database to the generated schema without losing data.
//!
//! New tables and indexes are created. A table whose definition changed is rebuilt and its rows
//! are copied. Dropping a column, changing a column's storage type, or adding a required column
//! without a default to a table that has rows is refused. Tables that left the contract are kept.

use rusqlite::{Connection, OptionalExtension, TransactionBehavior};

use crate::store::{quote, Column, Kind, Table};
use crate::{Error, Result};

pub(crate) fn migrate(connection: &mut Connection, tables: &[Table]) -> Result<()> {
    // Rebuilding a referenced table must not run its cascades. Keys are checked before commit.
    connection.pragma_update(None, "foreign_keys", false)?;
    let result = apply(connection, tables);
    connection.pragma_update(None, "foreign_keys", true)?;
    result
}

fn apply(connection: &mut Connection, tables: &[Table]) -> Result<()> {
    let transaction = connection.transaction_with_behavior(TransactionBehavior::Immediate)?;
    transaction.execute_batch(
        "CREATE TABLE IF NOT EXISTS _dryv_tables (name TEXT PRIMARY KEY, body TEXT NOT NULL)",
    )?;
    let mut changed = false;
    for table in tables {
        let exists = transaction
            .query_row(
                "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = ?",
                [table.name],
                |_| Ok(()),
            )
            .optional()?
            .is_some();
        let applied: Option<String> = transaction
            .query_row(
                "SELECT body FROM _dryv_tables WHERE name = ?",
                [table.name],
                |row| row.get(0),
            )
            .optional()?;
        if exists && applied.as_deref() == Some(table.body) {
            continue;
        }
        if exists {
            rebuild(&transaction, table)?;
        } else {
            create(&transaction, table.name, table)?;
        }
        transaction.execute(
            "INSERT INTO _dryv_tables (name, body) VALUES (?, ?) \
             ON CONFLICT (name) DO UPDATE SET body = excluded.body",
            [table.name, table.body],
        )?;
        changed = true;
    }
    for table in tables {
        changed |= indexes(&transaction, table)?;
    }
    if changed {
        let broken: Option<String> = transaction
            .query_row("PRAGMA foreign_key_check", [], |row| row.get(0))
            .optional()?;
        if let Some(table) = broken {
            return Err(Error::Migration(format!(
                "rows in {table} reference rows that do not exist"
            )));
        }
    }
    transaction.commit()?;
    Ok(())
}

fn create(connection: &Connection, name: &str, table: &Table) -> Result<()> {
    connection.execute_batch(&format!("CREATE TABLE {} {}", quote(name), table.body))?;
    Ok(())
}

fn sql_type(column: &Column) -> &'static str {
    match column.kind {
        Kind::Text | Kind::Json => "TEXT",
        Kind::Integer | Kind::Boolean => "INTEGER",
        Kind::Real => "REAL",
    }
}

fn rebuild(connection: &Connection, table: &Table) -> Result<()> {
    let existing: Vec<(String, String)> = connection
        .prepare("SELECT name, type FROM pragma_table_info(?)")?
        .query_map([table.name], |row| Ok((row.get(0)?, row.get(1)?)))?
        .collect::<rusqlite::Result<_>>()?;
    let refuse = |reason: String| Err(Error::Migration(format!("{}: {reason}", table.name)));
    for (name, kind) in &existing {
        match table.columns.iter().find(|column| column.name == name) {
            None => return refuse(format!("column {name} would be dropped")),
            Some(column) if !kind.eq_ignore_ascii_case(sql_type(column)) => {
                return refuse(format!(
                    "column {name} would change from {kind} to {}",
                    sql_type(column)
                ));
            }
            Some(_) => {}
        }
    }
    let rows: bool = connection.query_row(
        &format!("SELECT EXISTS (SELECT 1 FROM {})", quote(table.name)),
        [],
        |row| row.get(0),
    )?;
    let added = table
        .columns
        .iter()
        .filter(|column| !existing.iter().any(|(name, _)| name == column.name));
    for column in added {
        if rows && column.not_null && !column.has_default {
            return refuse(format!(
                "new required column {} has no default for the existing rows",
                column.name
            ));
        }
    }
    let temporary = format!("_dryv_new_{}", table.name);
    create(connection, &temporary, table)?;
    let columns: Vec<_> = existing.iter().map(|(name, _)| quote(name)).collect();
    let columns = columns.join(", ");
    connection.execute_batch(&format!(
        "INSERT INTO {new} ({columns}) SELECT {columns} FROM {old}; \
         DROP TABLE {old}; ALTER TABLE {new} RENAME TO {old};",
        new = quote(&temporary),
        old = quote(table.name),
    ))?;
    Ok(())
}

/// Indexes named `ix_` or `ux_` belong to the generated schema.
fn indexes(connection: &Connection, table: &Table) -> Result<bool> {
    let existing: Vec<(String, String)> = connection
        .prepare(
            "SELECT name, sql FROM sqlite_schema WHERE type = 'index' AND tbl_name = ? \
             AND (name GLOB 'ix_*' OR name GLOB 'ux_*')",
        )?
        .query_map([table.name], |row| Ok((row.get(0)?, row.get(1)?)))?
        .collect::<rusqlite::Result<_>>()?;
    let mut changed = false;
    for (name, sql) in &existing {
        if !table.indexes.iter().any(|index| index.name == name && index.sql == sql) {
            connection.execute_batch(&format!("DROP INDEX {}", quote(name)))?;
            changed = true;
        }
    }
    for index in table.indexes {
        if !existing.iter().any(|(name, sql)| index.name == name && index.sql == sql) {
            connection.execute_batch(index.sql)?;
            changed = true;
        }
    }
    Ok(changed)
}
