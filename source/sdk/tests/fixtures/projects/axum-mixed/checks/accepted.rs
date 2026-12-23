// This comment and the spacing below are project owned.
use shelf_api::models::{ShelfLabel, ShelfResult};

pub fn execute(input: ShelfLabel) -> Result<Vec<ShelfResult>, &'static str> {
    Ok((0..2).map(|_| ShelfResult { code: input.code.clone() }).collect())
}
