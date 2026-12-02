import SwiftUI

// Research probe: target representation, not canonical Dryv vocabulary.
private enum ProbeState { case loading, empty, ready, validationError, operationError, success }
private let roleContentPrimary = Color(red: 0.063, green: 0.125, blue: 0.102)
private let roleSurfaceBackground = Color(red: 0.969, green: 0.984, blue: 0.976)
private let roleSurfaceElevated = Color.white
private let roleActionPrimary = Color(red: 0.063, green: 0.725, blue: 0.506)
private let roleActionDanger = Color(red: 0.863, green: 0.149, blue: 0.149)
private let roleBorderDefault = Color(red: 0.722, green: 0.788, blue: 0.757)
private let roleFocusIndicator = Color(red: 0.016, green: 0.471, blue: 0.341)

@main struct DryvProofApp: App {
    var body: some Scene { WindowGroup { UsersProof(state: .ready) } }
}

private struct UsersProof: View {
    let state: ProbeState
    @Environment(\.horizontalSizeClass) private var sizeClass
    @Environment(\.colorScheme) private var colorScheme
    @State private var showingCreate = false

    var body: some View {
        NavigationSplitView {
            List { NavigationLink("Users", value: "users"); Button("Create user") { showingCreate = true } }
                .navigationTitle("Admin")
        } detail: {
            Group {
                switch state {
                case .loading: ProgressView("Loading users")
                case .empty: ContentUnavailableView("No users yet", systemImage: "person.2")
                case .operationError: ContentUnavailableView("Users could not be loaded", systemImage: "exclamationmark.triangle")
                default: Table(["Amina"]) { TableColumn("Name") { Text($0) }; TableColumn("Status") { _ in Text("active") }; TableColumn("Action") { _ in Button("Suspend") {}.tint(roleActionDanger) } }
                }
            }
            .padding(sizeClass == .compact ? 12 : 24)
            .foregroundStyle(roleContentPrimary)
            .background(colorScheme == .dark ? Color.black : roleSurfaceBackground)
            .sheet(isPresented: $showingCreate) { CreateUserProof() }
        }
        .tint(roleActionPrimary)
    }
}

private struct CreateUserProof: View {
    @Environment(\.dismiss) private var dismiss
    @State private var name = ""
    var body: some View {
        Form { TextField("Display name", text: $name); if name.isEmpty { Text("Display name is required.").foregroundStyle(roleActionDanger) } }
            .navigationTitle("Create user")
            .toolbar { Button("Save") { dismiss() }.disabled(name.isEmpty) }
            .background(roleSurfaceElevated)
            .accessibilityElement(children: .contain)
    }
}
