//! Two owners and two readers. A generated query supplies each owner's current membership.
mod proof;

use axum::{
    body::{to_bytes, Body},
    http::{header, request::Parts, Request},
    Router,
};
use proof::Log;
use sea_orm::{ConnectionTrait, Database, DatabaseConnection};
use std::sync::{Arc, RwLock};
use tower::ServiceExt;
use workspace_api::{
    models::{
        OrganizationRole, OrganizationWorkspace, OrganizationWorkspaceView, OrganizationWorkspaces,
    },
    persistence::{Caller, DatabaseService},
    policies::*,
    routers::{build_organization_workspaces_router, OrganizationWorkspacesService},
    security::{Guard, RateLimit, Requirements},
    ApiError,
};

const ALICE: &str = "10000000-0000-0000-0000-000000000001";
const BOB: &str = "10000000-0000-0000-0000-000000000002";
#[derive(Clone)]
struct Access(DatabaseConnection, Arc<RwLock<Option<String>>>);

impl Access {
    async fn membership(
        &self,
        caller: Option<&Caller>,
    ) -> Result<OrganizationWorkspaces, ApiError> {
        let mut rows = DatabaseService::new(self.0.clone(), self.clone())
            .list_workspaces(caller.cloned())
            .await?;
        if rows.len() != 1 {
            return Err(ApiError::denied());
        }
        rows.pop().ok_or_else(ApiError::denied)
    }
}

#[async_trait::async_trait]
impl PolicyEvaluator for Access {
    async fn organization_signed_in(
        &self,
        caller: Option<&Caller>,
    ) -> Result<OrganizationSignedInContext, ApiError> {
        let id = caller.ok_or_else(ApiError::denied)?.subject.clone();
        if id != ALICE && id != BOB {
            return Err(ApiError::denied());
        }
        Ok(OrganizationSignedInContext { account_id: id })
    }

    async fn organization_current_workspace(
        &self,
        caller: Option<&Caller>,
    ) -> Result<OrganizationCurrentWorkspaceContext, ApiError> {
        // Two verified readers can switch between the fixture's two workspaces.
        if matches!(caller.map(|c| c.subject.as_str()), Some("first" | "second")) {
            let organization_id = self
                .1
                .read()
                .unwrap()
                .clone()
                .ok_or_else(ApiError::denied)?;
            return Ok(OrganizationCurrentWorkspaceContext { organization_id });
        }
        Ok(OrganizationCurrentWorkspaceContext {
            organization_id: self.membership(caller).await?.id,
        })
    }

    async fn organization_viewer(
        &self,
        caller: Option<&Caller>,
    ) -> Result<OrganizationViewerContext, ApiError> {
        self.membership(caller).await?;
        Ok(OrganizationViewerContext {})
    }
    async fn organization_owner(
        &self,
        caller: Option<&Caller>,
    ) -> Result<OrganizationOwnerContext, ApiError> {
        if self.membership(caller).await?.role != OrganizationRole::Owner {
            return Err(ApiError::denied());
        }
        Ok(OrganizationOwnerContext {})
    }
    async fn organization_admin(
        &self,
        caller: Option<&Caller>,
    ) -> Result<OrganizationAdminContext, ApiError> {
        if !matches!(
            self.membership(caller).await?.role,
            OrganizationRole::Owner | OrganizationRole::Admin
        ) {
            return Err(ApiError::denied());
        }
        Ok(OrganizationAdminContext {})
    }
    async fn organization_verified(
        &self,
        caller: Option<&Caller>,
    ) -> Result<OrganizationVerifiedContext, ApiError> {
        self.organization_signed_in(caller).await?;
        Ok(OrganizationVerifiedContext {})
    }
    async fn organization_fresh(
        &self,
        caller: Option<&Caller>,
    ) -> Result<OrganizationFreshContext, ApiError> {
        if self.organization_signed_in(caller).await?.account_id != ALICE {
            return Err(ApiError::denied());
        }
        Ok(OrganizationFreshContext {})
    }
}

#[async_trait::async_trait]
impl Guard for Access {
    async fn authenticate(&self, request: &Parts) -> Result<Caller, ApiError> {
        let subject = match request
            .headers
            .get(header::AUTHORIZATION)
            .and_then(|header| header.to_str().ok())
        {
            Some("Bearer alice") => ALICE,
            Some("Bearer bob") => BOB,
            Some("Bearer reader") => "first",
            Some("Bearer colleague") => "second",
            _ => return Err(ApiError::denied()),
        };
        Ok(Caller {
            subject: subject.into(),
        })
    }
    async fn authorize(
        &self,
        policy: &'static str,
        caller: Option<&Caller>,
        _: &'static Requirements,
        _: &Parts,
    ) -> Result<(), ApiError> {
        match policy {
            "#/policies/organization.SignedIn" => {
                self.organization_signed_in(caller).await?;
            }
            "#/policies/organization.CurrentWorkspace" => {
                self.organization_current_workspace(caller).await?;
            }
            "#/policies/organization.Admin" => {
                self.organization_admin(caller).await?;
            }
            "#/policies/organization.Owner" => {
                self.organization_owner(caller).await?;
            }
            "#/policies/organization.Viewer" => {
                self.organization_viewer(caller).await?;
            }
            "#/policies/organization.Verified" => {
                self.organization_verified(caller).await?;
            }
            "#/policies/organization.Fresh" => {
                self.organization_fresh(caller).await?;
            }
            _ => return Err(ApiError::denied()),
        }
        Ok(())
    }
    async fn trusted(
        &self,
        _: &'static str,
        _: Option<&Caller>,
        _: &Parts,
    ) -> Result<String, ApiError> {
        Err(ApiError::denied())
    }
    async fn limit(
        &self,
        _: RateLimit,
        _: &str,
        _: Option<&Caller>,
        _: &'static Requirements,
        _: &Parts,
    ) -> Result<(), ApiError> {
        Err(ApiError::denied())
    }
}

async fn call(
    router: &Router,
    actor: &str,
    method: &str,
    path: &str,
    body: &'static str,
    status: u16,
) -> Vec<u8> {
    let request = Request::builder()
        .method(method)
        .uri(path)
        .header("X-Request-ID", "client-id-is-untrusted")
        .header(header::COOKIE, "session=secret-cookie")
        .header(header::CONTENT_TYPE, "application/json")
        .header(header::AUTHORIZATION, format!("Bearer {actor}"))
        .body(Body::from(body))
        .unwrap();
    let response = router.clone().oneshot(request).await.unwrap();
    let received = response.status().as_u16();
    let data = to_bytes(response.into_body(), 65536)
        .await
        .unwrap()
        .to_vec();
    assert_eq!(
        received,
        status,
        "{actor}: {method} {path}: {}",
        String::from_utf8_lossy(&data)
    );
    data
}

async fn list(router: &Router, actor: &str) -> Vec<OrganizationWorkspaces> {
    serde_json::from_slice(&call(router, actor, "GET", "/organizations", "", 200).await).unwrap()
}

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt()
        .with_max_level(tracing_subscriber::filter::LevelFilter::WARN)
        .init();
    let db = Database::connect(std::env::var("DATABASE_URL").unwrap())
        .await
        .unwrap();
    db.execute_unprepared(workspace_api::persistence::CACHE_TABLE)
        .await
        .unwrap();
    let scope = Arc::new(RwLock::new(None));
    let access = Access(db.clone(), scope.clone());
    let log = Arc::new(Log::default());
    let service = Arc::new(DatabaseService::new(db.clone(), access.clone()));
    let router = build_organization_workspaces_router(service, Arc::new(access), log.clone());
    call(
        &router,
        "anonymous",
        "POST",
        "/organizations",
        "invalid",
        403,
    )
    .await;
    assert!(list(&router, "alice").await.is_empty());
    let mut paths = Vec::new();
    for actor in ["alice", "bob"] {
        let body = call(
            &router,
            actor,
            "POST",
            "/organizations",
            r#"{"name":"Team"}"#,
            201,
        )
        .await;
        let created: OrganizationWorkspaceView = serde_json::from_slice(&body).unwrap();
        let rows = list(&router, actor).await;
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0].role, OrganizationRole::Owner);
        assert_eq!(rows[0].id, created.id);
        paths.push(format!("/organizations/{}", created.id));
    }
    let (mine, other) = (&paths[0], &paths[1]);
    assert_ne!(mine, other);
    proof::isolation(&db, &router, &scope, &log, mine, other).await;
    call(&router, "alice", "GET", other, "", 404).await;
    call(
        &router,
        "alice",
        "PATCH",
        other,
        r#"{"name":"Wrong","version":1}"#,
        409,
    )
    .await;
    call(&router, "alice", "DELETE", other, "", 404).await;
    call(&router, "bob", "DELETE", other, "", 403).await;
    let returned: OrganizationWorkspaceView =
        serde_json::from_slice(&proof::rename(&db, &router, mine).await).unwrap();
    assert_eq!(returned.name, "Renamed");
    assert_eq!(returned.version, 2);
    proof::invalidated(&db, &router).await;
    call(
        &router,
        "alice",
        "PATCH",
        mine,
        r#"{"name":"Stale","version":1}"#,
        409,
    )
    .await;
    let renamed: OrganizationWorkspace =
        serde_json::from_slice(&call(&router, "alice", "GET", mine, "", 200).await).unwrap();
    assert_eq!(renamed.name, "Renamed");
    assert_eq!(renamed.version, 2);
    call(&router, "alice", "DELETE", mine, "", 204).await;
    assert!(list(&router, "alice").await.is_empty());
    assert_eq!(list(&router, "bob").await[0].name, "Team");
    call(&router, "alice", "GET", mine, "", 403).await;
    proof::finished(&db, &log).await;
    println!("Five generated routes passed: atomic team and membership creation, scoped list, scoped reads, conditional rename, fresh owner delete and cascade.");
}
