use axum::{
    extract::Request,
    middleware::{self, Next},
    response::Response,
};
use dryv_axum_backend::{
    persistence::{Caller, DatabaseService, PolicyEvaluator},
    routers::{build_filesystem_folders_router, build_reference_reads_router},
    ApiError,
};
use std::sync::Arc;

struct Policies;
#[async_trait::async_trait]
impl PolicyEvaluator for Policies {
    async fn reference_tenant(
        &self,
        caller: Option<&Caller>,
    ) -> Result<dryv_axum_backend::policies::ReferenceTenantContext, ApiError> {
        let caller = caller.ok_or_else(ApiError::denied)?;
        Ok(dryv_axum_backend::policies::ReferenceTenantContext {
            tenant_id: caller.subject.clone(),
        })
    }
}
// Fixture-only principal adapter. Production installs Caller after authenticating a session/token.
async fn principal(mut request: Request, next: Next) -> Response {
    if let Some(value) = request
        .headers()
        .get("x-test-principal")
        .and_then(|value| value.to_str().ok())
    {
        let caller = Caller {
            subject: value.to_owned(),
        };
        request.extensions_mut().insert(caller);
    }
    next.run(request).await
}
#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let database = sea_orm::Database::connect(std::env::var("DATABASE_URL")?).await?;
    let service = Arc::new(DatabaseService::new(database, Policies));
    let app = build_reference_reads_router(service.clone())
        .merge(build_filesystem_folders_router(service))
        .layer(middleware::from_fn(principal));
    let listener = tokio::net::TcpListener::bind("127.0.0.1:8798").await?;
    println!("READY http://127.0.0.1:8798");
    axum::serve(listener, app).await?;
    Ok(())
}
