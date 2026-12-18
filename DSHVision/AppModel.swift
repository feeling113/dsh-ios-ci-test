import SwiftUI
import Combine

enum CameraMode: Equatable {
    case backVision
    case frontAR
}

final class AppModel: ObservableObject {
    @Published var mode: CameraMode = .backVision
    @Published var fps: Double = 0
    @Published var showMesh: Bool = true
    @Published var statusText: String? = nil

    weak var controller: CameraViewController?

    var headerText: String {
        let prefix = mode == .frontAR ? "AR 人脸追踪" : "AI 视觉识别"
        if fps > 0 {
            return prefix + " · 检测 " + String(format: "%.1f", fps) + " 帧/秒"
        }
        return "\(prefix) · 检测 -- 帧/秒"
    }
}
