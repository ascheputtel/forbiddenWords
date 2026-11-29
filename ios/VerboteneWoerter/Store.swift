import Foundation
import StoreKit

/// The one-time purchase that opens all themes (StoreKit 2).
///
/// The page asks through the commands "storeInfo", "storeBuy" and "storeRestore".
/// The answer goes back through `onChange` (what is owned, the price) or
/// `onProblem` (a short code). Both are called on the main thread.
///
/// The product is a non-consumable with the ID below. It has to exist in
/// App Store Connect, or in a StoreKit configuration file while testing in Xcode.
final class Store {
    static let productID = "de.foxley.verbotenewoerter.premium"

    /// owned, the price as the store shows it (empty while unknown), product loaded
    var onChange: ((Bool, String, Bool) -> Void)?
    /// "cancelled", "pending", "failed", "nothing" (nothing to restore), "offline"
    var onProblem: ((String) -> Void)?

    private var product: Product?
    private var updates: Task<Void, Never>?

    init() {
        // Purchases that end outside the app: approved by a parent, made on
        // another device, refunded.
        updates = Task { [weak self] in
            for await result in StoreKit.Transaction.updates {
                if case .verified(let transaction) = result {
                    await transaction.finish()
                }
                await self?.report()
            }
        }
    }

    /// Tells the page what is owned and what the purchase costs.
    func info() {
        Task { await report() }
    }

    func buy() {
        Task {
            guard let product = await loadProduct() else {
                await tell("offline")
                return
            }
            do {
                let result = try await product.purchase()
                switch result {
                case .success(let verification):
                    if case .verified(let transaction) = verification {
                        await transaction.finish()
                        await report()
                    } else {
                        await tell("failed")
                    }
                case .pending:
                    await tell("pending")
                case .userCancelled:
                    await tell("cancelled")
                @unknown default:
                    await tell("failed")
                }
            } catch {
                await tell("failed")
            }
        }
    }

    /// Asks the App Store again, for a purchase made with the same Apple account.
    func restore() {
        Task {
            do {
                try await AppStore.sync()
            } catch StoreKitError.userCancelled {
                await tell("cancelled")
                return
            } catch {
                await tell("offline")
                return
            }
            if await isOwned() {
                await report()
            } else {
                await tell("nothing")
            }
        }
    }

    @MainActor
    private func loadProduct() async -> Product? {
        if let known = product { return known }
        let found = try? await Product.products(for: [Store.productID])
        product = found?.first
        return product
    }

    private func isOwned() async -> Bool {
        for await result in StoreKit.Transaction.currentEntitlements {
            if case .verified(let transaction) = result,
               transaction.productID == Store.productID,
               transaction.revocationDate == nil {
                return true
            }
        }
        return false
    }

    @MainActor
    private func report() async {
        let owned = await isOwned()
        let product = await loadProduct()
        onChange?(owned, product?.displayPrice ?? "", product != nil)
    }

    @MainActor
    private func tell(_ code: String) {
        onProblem?(code)
    }
}
