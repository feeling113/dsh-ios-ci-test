import SwiftUI
import UIKit

struct CameraView: UIViewControllerRepresentable {
    @ObservedObject var model: AppModel

    func makeUIViewController(context: Context) -> CameraViewController {
        let vc = CameraViewController(model: model)
        model.controller = vc
        return vc
    }

    func updateUIViewController(_ uiViewController: CameraViewController, context: Context) {}
}
