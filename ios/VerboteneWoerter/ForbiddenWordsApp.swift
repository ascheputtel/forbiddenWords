import SwiftUI

@main
struct ForbiddenWordsApp: App {
    var body: some Scene {
        WindowGroup {
            GameView()
                .ignoresSafeArea()
        }
    }
}
