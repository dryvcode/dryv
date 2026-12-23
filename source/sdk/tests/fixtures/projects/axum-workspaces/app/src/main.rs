//! Workspace access uses the active membership for the caller and the requested organization.
mod proof;

use axum::{
    body::{to_bytes, Body},
    http::{header, request::Parts, Request},
    Router,
};
use proof::Log;
use sea_orm::{ConnectionTrait, Database, DbBackend, Statement};
use std::sync::{Arc, RwLock};
use tower::ServiceExt;
use workspace_api::{
    models::{
        OrganizationRole, OrganizationWorkspace, OrganizationWorkspaceView, OrganizationWorkspaces,
    },
    persistence::{Caller, DatabaseService},
    policies::*,
    routers::build_organization_workspaces_router,
    security::{Guard, RateLimit, Requirements},
    ApiError,
};

const ALICE: &str = "10000000-0000-0000-0000-000000000001";
const BOB: &str = "10000000-0000-0000-0000-000000000002";
#[derive(Clone)]
struct Access(Arc<RwLock<Option<String>>>);

fn account(caller: Option<&Caller>) -> Result<&str, ApiError> {
    match caller.map(|c| c.subject.as_str()) {
        Some(id @ (ALICE | BOB)) => Ok(id),
        _ => Err(ApiError::denied()),
    }
}

struct Membership {
    organization_id: String,
    role: OrganizationRole,
}

async fn membership(request: PolicyRequest<'_>) -> Result<Membership, ApiError> {
    let id = match request.target {
        PolicyTarget::OrganizationGetOrganization { id }
        | PolicyTarget::OrganizationRenameOrganization { id }
        | PolicyTarget::OrganizationDeleteOrganization { id } => id,
        _ => return Err(ApiError::denied()),
    };
    let caller = account(request.caller)?;
    // Hold the membership against a concurrent role change or revocation until commit.
    let row = request
        .transaction
        .query_one_raw(Statement::from_sql_and_values(
            DbBackend::Postgres,
            "SELECT organization_id::text AS workspace, role::text AS role
         FROM organization.memberships
         WHERE account_id = $1::text::uuid AND organization_id = $2::text::uuid
           AND deleted_at IS NULL FOR SHARE",
            [caller.to_owned().into(), id.clone().into()],
        ))
        .await
        .map_err(|_| ApiError::internal())?
        .ok_or_else(ApiError::denied)?;
    let role: String = row.try_get("", "role").map_err(|_| ApiError::internal())?;
    Ok(Membership {
        organization_id: row
            .try_get("", "workspace")
            .map_err(|_| ApiError::internal())?,
        role: match role.as_str() {
            "owner" => OrganizationRole::Owner,
            "admin" => OrganizationRole::Admin,
            "member" => OrganizationRole::Member,
            "viewer" => OrganizationRole::Viewer,
            _ => return Err(ApiError::denied()),
        },
    })
}

#[async_trait::async_trait]
impl PolicyEvaluator for Access {
    async fn organization_signed_in(
        &self,
        request: PolicyRequest<'_>,
    ) -> Result<OrganizationSignedInContext, ApiError> {
        Ok(OrganizationSignedInContext {
            account_id: account(request.caller)?.to_owned(),
        })
    }

    async fn organization_current_workspace(
        &self,
        request: PolicyRequest<'_>,
    ) -> Result<OrganizationCurrentWorkspaceContext, ApiError> {
        let organization_id = match request.target {
            // These readers have an independently selected server-side workspace.
            PolicyTarget::OrganizationActive {}
                if matches!(
                    request.caller.map(|c| c.subject.as_str()),
                    Some("first" | "second")
                ) =>
            {
                self.0
                    .read()
                    .unwrap()
                    .clone()
                    .ok_or_else(ApiError::denied)?
            }
            // A limited session is further restricted to a workspace chosen on the server.
            _ if request.caller.and_then(Caller::session_ref) == Some("limited") => self
                .0
                .read()
                .unwrap()
                .clone()
                .ok_or_else(ApiError::denied)?,
            _ => membership(request).await?.organization_id,
        };
        Ok(OrganizationCurrentWorkspaceContext { organization_id })
    }

    async fn organization_viewer(
        &self,
        request: PolicyRequest<'_>,
    ) -> Result<OrganizationViewerContext, ApiError> {
        membership(request).await?;
        Ok(OrganizationViewerContext {})
    }
    async fn organization_owner(
        &self,
        request: PolicyRequest<'_>,
    ) -> Result<OrganizationOwnerContext, ApiError> {
        if membership(request).await?.role != OrganizationRole::Owner {
            return Err(ApiError::denied());
        }
        Ok(OrganizationOwnerContext {})
    }
    async fn organization_admin(
        &self,
        request: PolicyRequest<'_>,
    ) -> Result<OrganizationAdminContext, ApiError> {
        if !matches!(
            membership(request).await?.role,
            OrganizationRole::Owner | OrganizationRole::Admin
        ) {
            return Err(ApiError::denied());
        }
        Ok(OrganizationAdminContext {})
    }
    async fn organization_verified(
        &self,
        request: PolicyRequest<'_>,
    ) -> Result<OrganizationVerifiedContext, ApiError> {
        account(request.caller)?;
        Ok(OrganizationVerifiedContext {})
    }
    async fn organization_fresh(
        &self,
        request: PolicyRequest<'_>,
    ) -> Result<OrganizationFreshContext, ApiError> {
        if account(request.caller)? != ALICE {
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
            Some("Bearer restricted") => return Caller::for_session(ALICE, "limited"),
            Some("Bearer bob") => BOB,
            Some("Bearer reader") => "first",
            Some("Bearer colleague") => "second",
            _ => return Err(ApiError::denied()),
        };
        Ok(Caller::new(subject))
    }
    async fn authorize(
        &self,
        policy: &'static str,
        caller: Option<&Caller>,
        route: &'static Requirements,
        _: &Parts,
    ) -> Result<(), ApiError> {
        // The early guard checks identity. Only generated repository routes below
        // can defer the target-dependent decision until after path validation.
        match (policy, route.operation) {
            ("#/policies/organization.CurrentWorkspace", "#/operations/organization.Active")
                if matches!(caller.map(|c| c.subject.as_str()), Some("first" | "second")) =>
            {
                Ok(())
            }
            ("#/policies/organization.SignedIn" | "#/policies/organization.Verified", _)
            | ("#/policies/organization.Viewer", "#/operations/organization.GetOrganization")
            | ("#/policies/organization.Admin", "#/operations/organization.RenameOrganization")
            | ("#/policies/organization.Owner", "#/operations/organization.DeleteOrganization")
            | (
                "#/policies/organization.CurrentWorkspace",
                "#/operations/organization.GetOrganization"
                | "#/operations/organization.RenameOrganization"
                | "#/operations/organization.DeleteOrganization",
            ) => account(caller).map(|_| ()),
            ("#/policies/organization.Fresh", _) if account(caller)? == ALICE => Ok(()),
            _ => Err(ApiError::denied()),
        }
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
    let access = Access(scope.clone());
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
    call(&router, "alice", "GET", other, "", 403).await;
    call(
        &router,
        "alice",
        "PATCH",
        other,
        r#"{"name":"Wrong","version":1}"#,
        403,
    )
    .await;
    call(&router, "alice", "DELETE", other, "", 403).await;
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
    proof::targets(&db, &router, &scope, mine, other).await;
    proof::revoke_during_write(&db, &router, mine).await;
    call(&router, "alice", "DELETE", mine, "", 204).await;
    assert!(list(&router, "alice").await.is_empty());
    assert_eq!(list(&router, "bob").await[0].name, "Team");
    call(&router, "alice", "GET", mine, "", 403).await;
    proof::finished(&db, &log).await;
    println!("Five generated routes passed: atomic team and membership creation, scoped list, scoped reads, conditional rename, fresh owner delete and cascade.");
}
