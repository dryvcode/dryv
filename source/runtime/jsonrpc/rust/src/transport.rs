//! Transports move bytes. They know nothing about JSON-RPC: a reader, a writer and, for a
//! spawned daemon, its child handle.

use std::io;
use std::process::Stdio;

use tokio::io::{AsyncRead, AsyncWrite};
use tokio::process::{Child, Command};

pub type BoxRead = Box<dyn AsyncRead + Send + Unpin>;
pub type BoxWrite = Box<dyn AsyncWrite + Send + Unpin>;

pub struct Duplex {
    pub reader: BoxRead,
    pub writer: BoxWrite,
    pub child: Option<Child>,
}

/// This process's own stdin and stdout, for a daemon the client spawned.
pub fn stdio() -> Duplex {
    Duplex {
        reader: Box::new(tokio::io::stdin()),
        writer: Box::new(tokio::io::stdout()),
        child: None,
    }
}

/// Runs the daemon as a child process and talks to it over its stdin and stdout. Its stderr is inherited (logs).
pub fn spawn_child(command: &str, args: &[String]) -> io::Result<Duplex> {
    let mut child = Command::new(command)
        .args(args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit())
        .kill_on_drop(true)
        .spawn()?;
    let stdin = child
        .stdin
        .take()
        .ok_or_else(|| io::Error::other("child has no stdin"))?;
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| io::Error::other("child has no stdout"))?;
    Ok(Duplex {
        reader: Box::new(stdout),
        writer: Box::new(stdin),
        child: Some(child),
    })
}

/// Connects to a Unix domain socket path.
#[cfg(unix)]
pub async fn connect(path: &str) -> io::Result<Duplex> {
    let stream = tokio::net::UnixStream::connect(path).await?;
    let (reader, writer) = stream.into_split();
    Ok(Duplex {
        reader: Box::new(reader),
        writer: Box::new(writer),
        child: None,
    })
}

/// Connects to a Windows named pipe path such as `\\.\pipe\dryv-daemon`.
#[cfg(windows)]
pub async fn connect(path: &str) -> io::Result<Duplex> {
    let client = tokio::net::windows::named_pipe::ClientOptions::new().open(path)?;
    let (reader, writer) = tokio::io::split(client);
    Ok(Duplex {
        reader: Box::new(reader),
        writer: Box::new(writer),
        child: None,
    })
}

/// Accepts connections on a local socket.
pub struct Listener {
    #[cfg(unix)]
    inner: tokio::net::UnixListener,
    #[cfg(windows)]
    path: String,
    #[cfg(windows)]
    next: tokio::net::windows::named_pipe::NamedPipeServer,
}

impl Listener {
    /// Binds a Unix socket path (a stale socket file is removed first) or a Windows named pipe path.
    #[cfg(unix)]
    pub fn bind(path: &str) -> io::Result<Self> {
        let _ = std::fs::remove_file(path);
        Ok(Self {
            inner: tokio::net::UnixListener::bind(path)?,
        })
    }

    #[cfg(windows)]
    pub fn bind(path: &str) -> io::Result<Self> {
        use tokio::net::windows::named_pipe::ServerOptions;
        let next = ServerOptions::new()
            .first_pipe_instance(true)
            .create(path)?;
        Ok(Self {
            path: path.to_owned(),
            next,
        })
    }

    #[cfg(unix)]
    pub async fn accept(&mut self) -> io::Result<Duplex> {
        let (stream, _) = self.inner.accept().await?;
        let (reader, writer) = stream.into_split();
        Ok(Duplex {
            reader: Box::new(reader),
            writer: Box::new(writer),
            child: None,
        })
    }

    #[cfg(windows)]
    pub async fn accept(&mut self) -> io::Result<Duplex> {
        use tokio::net::windows::named_pipe::ServerOptions;
        self.next.connect().await?;
        let connected = std::mem::replace(&mut self.next, ServerOptions::new().create(&self.path)?);
        let (reader, writer) = tokio::io::split(connected);
        Ok(Duplex {
            reader: Box::new(reader),
            writer: Box::new(writer),
            child: None,
        })
    }
}
