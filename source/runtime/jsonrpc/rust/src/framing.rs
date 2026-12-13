//! Newline-delimited JSON: one message per line, UTF-8, `\n` terminated.

use serde_json::Value;
use tokio::io::AsyncRead;
use tokio_util::codec::{FramedRead, LinesCodec};

/// Longest accepted line, in bytes.
pub const DEFAULT_MAX_LINE_BYTES: usize = 16 * 1024 * 1024;

/// A stream of lines (without the newline; `\r\n` is accepted; empty lines are dropped by callers).
pub fn lines<R: AsyncRead + Unpin>(reader: R) -> FramedRead<R, LinesCodec> {
    FramedRead::new(
        reader,
        LinesCodec::new_with_max_length(DEFAULT_MAX_LINE_BYTES),
    )
}

/// One message as one line, newline included. `serde_json` never emits a raw newline.
pub fn encode(message: &Value) -> String {
    let mut line = message.to_string();
    line.push('\n');
    line
}

/// What one received line is.
#[derive(Debug, PartialEq)]
pub enum Parsed {
    Object(serde_json::Map<String, Value>),
    /// Valid JSON that is not an object (a batch array, a number...): an invalid request.
    Invalid,
    /// Not JSON.
    ParseError,
}

pub fn parse(line: &str) -> Parsed {
    match serde_json::from_str::<Value>(line) {
        Ok(Value::Object(object)) => Parsed::Object(object),
        Ok(_) => Parsed::Invalid,
        Err(_) => Parsed::ParseError,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_message_is_one_line() {
        assert_eq!(
            encode(&serde_json::json!({"a": "x\ny"})),
            "{\"a\":\"x\\ny\"}\n"
        );
    }

    #[test]
    fn parse_tells_the_faults_apart() {
        assert_eq!(parse("not json"), Parsed::ParseError);
        assert_eq!(parse("[1]"), Parsed::Invalid);
        assert!(matches!(parse("{\"a\":1}"), Parsed::Object(_)));
    }
}
