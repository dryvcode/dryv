//! Brings an existing database to the generated schema without losing data.
//!
//! Renamed tables and columns are renamed, and new tables and indexes are created. A table whose
//! definition changed is rebuilt and its rows are copied, after the backfill had a chance to fill
//! its new columns. Dropping a column, changing a column's storage type, or leaving a required
//! column without a value is refused. Tables that left the contract are kept.

use rusqlite::{Connection, OptionalExtension, TransactionBehavior};

use crate::store::{quote, Column, Kind, Table};
use crate::{Error, Result};

pub(crate) fn migrate<F>(connection: &mut Connection, tables: &[Table], backfill: F) -> Result<()>
where
    F: FnOnce(&Connection) -> Result<()>,
{
    // Rebuilding a referenced table must not run its cascades. Keys are checked before commit.
    connection.pragma_update(None, "foreign_keys", false)?;
    let result = apply(connection, tables, backfill);
    connection.pragma_update(None, "foreign_keys", true)?;
    result
}

fn apply<F>(connection: &mut Connection, tables: &[Table], backfill: F) -> Result<()>
where
    F: FnOnce(&Connection) -> Result<()>,
{
    let transaction = connection.transaction_with_behavior(TransactionBehavior::Immediate)?;
    transaction.execute_batch(
        "CREATE TABLE IF NOT EXISTS _dryv_tables (name TEXT PRIMARY KEY, body TEXT NOT NULL)",
    )?;
    let upgrading: bool = transaction.query_row(
        "SELECT EXISTS (SELECT 1 FROM _dryv_tables)",
        [],
        |row| row.get(0),
    )?;
    // Outdated triggers go first, so that they do not judge the rows of the upgrade.
    let mut changed = drop_triggers(&transaction, tables)?;
    for table in tables {
        changed |= rename(&transaction, table)?;
    }
    let mut created = false;
    let mut outdated = Vec::new();
    for table in tables {
        if !exists(&transaction, table.name)? {
            create(&transaction, table.name, table)?;
            record(&transaction, table)?;
            created = true;
            continue;
        }
        let applied: Option<String> = transaction
            .query_row(
                "SELECT body FROM _dryv_tables WHERE name = ?",
                [table.name],
                |row| row.get(0),
            )
            .optional()?;
        if applied.as_deref() != Some(table.body) {
            add_columns(&transaction, table)?;
            outdated.push(table);
        }
    }
    if upgrading && (created || !outdated.is_empty()) {
        backfill(&transaction)?;
        if transaction.is_autocommit() {
            return Err(Error::Migration("the backfill ended the upgrade transaction".into()));
        }
    }
    changed |= created || !outdated.is_empty();
    for table in outdated {
        rebuild(&transaction, table)?;
        record(&transaction, table)?;
    }
    for table in tables {
        changed |= indexes(&transaction, table)?;
    }
    for table in tables {
        changed |= triggers(&transaction, table)?;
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

fn exists(connection: &Connection, table: &str) -> Result<bool> {
    Ok(connection.query_row(
        "SELECT EXISTS (SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = ?)",
        [table],
        |row| row.get(0),
    )?)
}

fn record(connection: &Connection, table: &Table) -> Result<()> {
    connection.execute(
        "INSERT INTO _dryv_tables (name, body) VALUES (?, ?) \
         ON CONFLICT (name) DO UPDATE SET body = excluded.body",
        [table.name, table.body],
    )?;
    Ok(())
}

/// Column names and storage types.
fn columns(connection: &Connection, table: &str) -> Result<Vec<(String, String)>> {
    Ok(connection
        .prepare("SELECT name, type FROM pragma_table_info(?)")?
        .query_map([table], |row| Ok((row.get(0)?, row.get(1)?)))?
        .collect::<rusqlite::Result<_>>()?)
}

/// Renames what the contract says was renamed. Once done, the hints match nothing.
fn rename(connection: &Connection, table: &Table) -> Result<bool> {
    let mut changed = false;
    if let Some(old) = table.renamed_from {
        // Only tables this crate created are renamed.
        let managed: bool = connection.query_row(
            "SELECT EXISTS (SELECT 1 FROM _dryv_tables WHERE name = ?)",
            [old],
            |row| row.get(0),
        )?;
        if managed && exists(connection, old)? {
            if exists(connection, table.name)? {
                return Err(Error::Migration(format!(
                    "{old} was renamed to {}, but both tables exist",
                    table.name
                )));
            }
            connection.execute_batch(&format!(
                "ALTER TABLE {} RENAME TO {}",
                quote(old),
                quote(table.name)
            ))?;
            connection.execute("DELETE FROM _dryv_tables WHERE name = ?", [table.name])?;
            connection.execute(
                "UPDATE _dryv_tables SET name = ? WHERE name = ?",
                [table.name, old],
            )?;
            changed = true;
        }
    }
    if exists(connection, table.name)? {
        for column in table.columns {
            let Some(old) = column.renamed_from else {
                continue;
            };
            let existing = columns(connection, table.name)?;
            let has = |wanted: &str| existing.iter().any(|(name, _)| name == wanted);
            if has(old) && !has(column.name) {
                connection.execute_batch(&format!(
                    "ALTER TABLE {} RENAME COLUMN {} TO {}",
                    quote(table.name),
                    quote(old),
                    quote(column.name)
                ))?;
                changed = true;
            }
        }
    }
    Ok(changed)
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

/// Refuses changes that would lose data, then adds the new columns without their constraints, so
/// that the backfill can write them before the table is rebuilt.
fn add_columns(connection: &Connection, table: &Table) -> Result<()> {
    let existing = columns(connection, table.name)?;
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
    for column in table.columns {
        if existing.iter().any(|(name, _)| name == column.name) {
            continue;
        }
        let default = column
            .default
            .map_or_else(String::new, |value| format!(" DEFAULT {value}"));
        connection.execute_batch(&format!(
            "ALTER TABLE {} ADD COLUMN {} {}{default}",
            quote(table.name),
            quote(column.name),
            sql_type(column)
        ))?;
    }
    Ok(())
}

fn rebuild(connection: &Connection, table: &Table) -> Result<()> {
    for column in table.columns.iter().filter(|column| column.not_null) {
        let missing: bool = connection.query_row(
            &format!(
                "SELECT EXISTS (SELECT 1 FROM {} WHERE {} IS NULL)",
                quote(table.name),
                quote(column.name)
            ),
            [],
            |row| row.get(0),
        )?;
        if missing {
            return Err(Error::Migration(format!(
                "{}: required column {} has no value for existing rows; fill it in a backfill",
                table.name, column.name
            )));
        }
    }
    let temporary = format!("_dryv_new_{}", table.name);
    create(connection, &temporary, table)?;
    let names: Vec<_> = table.columns.iter().map(|column| quote(column.name)).collect();
    let names = names.join(", ");
    connection.execute_batch(&format!(
        "INSERT INTO {new} ({names}) SELECT {names} FROM {old}; \
         DROP TABLE {old}; ALTER TABLE {new} RENAME TO {old};",
        new = quote(&temporary),
        old = quote(table.name),
    ))?;
    Ok(())
}

/// Drops the triggers named `tg_` that the generated schema no longer has in this form.
fn drop_triggers(connection: &Connection, tables: &[Table]) -> Result<bool> {
    let existing: Vec<(String, String)> = connection
        .prepare("SELECT name, sql FROM sqlite_schema WHERE type = 'trigger' AND name GLOB 'tg_*'")?
        .query_map([], |row| Ok((row.get(0)?, row.get(1)?)))?
        .collect::<rusqlite::Result<_>>()?;
    let mut changed = false;
    for (name, sql) in &existing {
        let mut wanted = tables.iter().flat_map(|table| table.triggers);
        if !wanted.any(|trigger| trigger.name == name && trigger.sql == sql) {
            connection.execute_batch(&format!("DROP TRIGGER {}", quote(name)))?;
            changed = true;
        }
    }
    Ok(changed)
}

/// Creates the missing triggers. A new rule must also hold for the rows that already exist.
fn triggers(connection: &Connection, table: &Table) -> Result<bool> {
    let mut changed = false;
    for trigger in table.triggers {
        let present: bool = connection.query_row(
            "SELECT EXISTS (SELECT 1 FROM sqlite_schema WHERE type = 'trigger' AND name = ?)",
            [trigger.name],
            |row| row.get(0),
        )?;
        if present {
            continue;
        }
        if connection.query_row(trigger.violation, [], |row| row.get(0))? {
            return Err(Error::Migration(format!(
                "rows in {} break the rule of trigger {}",
                table.name, trigger.name
            )));
        }
        connection.execute_batch(trigger.sql)?;
        changed = true;
    }
    Ok(changed)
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
