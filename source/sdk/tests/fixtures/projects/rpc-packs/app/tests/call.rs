//! The generated client calls the generated server in a real child process.

use std::sync::{Arc, Mutex};
use std::time::Duration;

use fixture_client::client::{GetUserProfileParams, TouchUserParams};
use fixture_client::runtime::error::INVALID_PARAMS;
use fixture_client::runtime::ClientConfig;
use fixture_client::{Client, DeclaredFailure};
use fixture_types::models::{CoreDisplayName, CoreUserId, CoreUserProfile, CoreUserStatus};
use fixture_types::uuid::Uuid;

fn user_id(number: u128) -> CoreUserId {
    CoreUserId::new(Uuid::from_u128(number))
}

#[tokio::test]
async fn client_calls_server_with_one_set_of_types() {
    let client = Client::spawn(env!("CARGO_BIN_EXE_fixture-daemon"), &[], ClientConfig::default())
        .await
        .expect("the daemon starts");
    let user: CoreUserProfile = client
        .get_user_profile(GetUserProfileParams { id: user_id(1) })
        .await
        .expect("the profile is returned");
    assert_eq!(user.status, CoreUserStatus::AdminUser);
    assert_eq!(user.nickname, Some(None));

    let error = client.get_user_profile(GetUserProfileParams { id: user_id(2) }).await.expect_err("unknown id");
    assert!(matches!(DeclaredFailure::from_rpc_error(&error), Some(DeclaredFailure::CoreUserNotFound(_))));

    let seen = Arc::new(Mutex::new(Vec::new()));
    let sink = Arc::clone(&seen);
    let subscription = client.on_user_created(move |payload| sink.lock().expect("lock").push(payload.id.clone()));
    for id in [8, 10, 11] {
        let rejected = client.touch_user(TouchUserParams { id: user_id(id) }).await.unwrap_err();
        assert_eq!(rejected.code, fixture_client::runtime::error::UNAUTHORIZED);
    }
    let (first, second) = tokio::join!(
        client.touch_user(TouchUserParams { id: user_id(9) }),
        client.touch_user(TouchUserParams { id: user_id(9) })
    );
    let results = [first, second];
    assert_eq!(results.iter().filter(|item| item.is_ok()).count(), 1);
    let rejected = results.into_iter().find_map(Result::err).expect("one refusal");
    assert_eq!(rejected.code, fixture_client::runtime::error::UNAUTHORIZED);
    assert!(client.touch_user(TouchUserParams { id: user_id(9) }).await.is_err());
    tokio::time::sleep(Duration::from_millis(100)).await;
    drop(subscription);
    assert_eq!(*seen.lock().expect("lock"), vec![user_id(9)]);

    // Contract constraints hold on both sides of the wire.
    assert!(CoreDisplayName::new(String::new()).is_err());
    let raw: Result<CoreUserProfile, _> = client
        .rpc()
        .call("users.get", &serde_json::json!({ "id": "not-a-uuid" }), Default::default())
        .await;
    assert_eq!(raw.expect_err("rejected").code, INVALID_PARAMS);
    client.close().await;
}
