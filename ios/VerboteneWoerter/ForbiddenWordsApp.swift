import SwiftUI

@main
struct ForbiddenWordsApp: App {
    var body: some Scene {
        WindowGroup {
            GameView()
                .ignoresSafeArea()
                .preferredColorScheme(.dark)   // the page has one dark look, so the status bar is light
        }
    }
}
