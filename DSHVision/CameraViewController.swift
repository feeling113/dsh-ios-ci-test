import UIKit
import AVFoundation
import Vision
import ARKit
import SceneKit
import simd

final class CameraViewController: UIViewController, ARSCNViewDelegate, AVCaptureVideoDataOutputSampleBufferDelegate {

    private weak var model: AppModel?

    // 图层
    private let previewHost = UIView()
    private let overlayView = UIView()
    private var previewLayer: AVCaptureVideoPreviewLayer?
    private var arView: ARSCNView?
    private var meshLayer: CAShapeLayer?
    private var shapeLayers: [String: CAShapeLayer] = [:]
    private var featureLabels: [String: UILabel] = [:]

    // 后置摄像头 / Vision
    private let session = AVCaptureSession()
    private let videoQueue = DispatchQueue(label: "dshvision.camera.frames")
    private var backRunning = false
    private var didStart = false
    private var cachedSize = CGSize(width: 430, height: 932)
    private var backFpsCount = 0
    private var backFpsWindowStart = CACurrentMediaTime()
    private var backFpsLatest: Double = 0
    private var lastClassifyTime: TimeInterval = 0
    private var lastBackObject: String?
    private var lastBackStatusPublished: String?
    private var backStatusKey: String = "__init__"

    // 前置 ARKit TrueDepth
    private var arRunning = false
    private var showMesh = true
    private var arEdges: [(Int, Int)]?
    private var arFpsCount = 0
    private var arFpsWindowStart = CACurrentMediaTime()
    private var arFpsLatest: Double = 0
    private var lastARStatus: String?
    private var lastARDiagTime: TimeInterval = 0

    private static let colorFace = UIColor(red: 0.20, green: 1.00, blue: 0.45, alpha: 1.0)
    private static let colorForehead = UIColor(red: 0.76, green: 0.42, blue: 1.00, alpha: 1.0)
    private static let colorBrow = UIColor(red: 1.00, green: 0.82, blue: 0.10, alpha: 1.0)
    private static let colorEye = UIColor(red: 0.10, green: 0.85, blue: 1.00, alpha: 1.0)
    private static let colorNose = UIColor(red: 1.00, green: 0.55, blue: 0.10, alpha: 1.0)
    private static let colorMouth = UIColor(red: 1.00, green: 0.25, blue: 0.45, alpha: 1.0)

    private static let objectNamesZH: [String: String] = [
        "person": "人", "people": "人", "human": "人", "face": "人脸",
        "dog": "狗", "puppy": "小狗", "cat": "猫", "kitten": "小猫", "bird": "鸟",
        "fish": "鱼", "horse": "马", "animal": "动物",
        "car": "汽车", "automobile": "汽车", "bus": "公交车", "truck": "卡车",
        "bicycle": "自行车", "motorcycle": "摩托车", "train": "火车", "airplane": "飞机",
        "boat": "船", "vehicle": "交通工具",
        "bottle": "瓶子", "cup": "杯子", "mug": "马克杯", "glass": "玻璃杯",
        "bowl": "碗", "plate": "盘子", "food": "食物", "fruit": "水果", "vegetable": "蔬菜",
        "coffee": "咖啡", "drink": "饮料", "apple": "苹果", "banana": "香蕉",
        "chair": "椅子", "table": "桌子", "desk": "书桌", "sofa": "沙发", "couch": "沙发",
        "bed": "床", "door": "门", "window": "窗户", "lamp": "灯", "clock": "时钟",
        "book": "书", "notebook": "笔记本", "paper": "纸", "pen": "笔", "pencil": "铅笔",
        "phone": "手机", "cellphone": "手机", "mobile phone": "手机", "smartphone": "手机",
        "laptop": "笔记本电脑", "computer": "电脑", "monitor": "显示器",
        "keyboard": "键盘", "mouse": "鼠标", "television": "电视", "tv": "电视",
        "headphones": "耳机", "camera": "相机", "watch": "手表", "bag": "包",
        "backpack": "背包", "umbrella": "雨伞", "key": "钥匙", "wallet": "钱包",
        "shoe": "鞋", "hat": "帽子", "shirt": "衬衫", "clothing": "衣物",
        "plant": "植物", "flower": "花", "tree": "树", "grass": "草", "leaf": "叶子",
        "building": "建筑", "house": "房子", "sky": "天空", "cloud": "云",
        "water": "水", "mountain": "山", "road": "道路", "street": "街道",
        "sign": "标志", "wall": "墙", "floor": "地板", "ceiling": "天花板"
    ]

    private static let blendZH: [String: String] = [
        "jawOpen": "张嘴", "jawForward": "下巴前伸", "jawLeft": "下巴左偏", "jawRight": "下巴右偏",
        "mouthClose": "闭嘴", "mouthFunnel": "嘟嘴", "mouthPucker": "撅嘴",
        "mouthSmileLeft": "微笑·左", "mouthSmileRight": "微笑·右",
        "mouthFrownLeft": "撇嘴·左", "mouthFrownRight": "撇嘴·右",
        "mouthDimpleLeft": "嘴角窝·左", "mouthDimpleRight": "嘴角窝·右",
        "mouthStretchLeft": "嘴角拉·左", "mouthStretchRight": "嘴角拉·右",
        "mouthRollLower": "下唇内卷", "mouthRollUpper": "上唇内卷",
        "mouthShrugLower": "下唇耸", "mouthShrugUpper": "上唇耸",
        "mouthPressLeft": "抿嘴·左", "mouthPressRight": "抿嘴·右",
        "mouthLowerDownLeft": "下唇下拉·左", "mouthLowerDownRight": "下唇下拉·右",
        "mouthUpperUpLeft": "上唇上提·左", "mouthUpperUpRight": "上唇上提·右",
        "tongueOut": "伸舌",
        "eyeBlinkLeft": "左眼闭合", "eyeBlinkRight": "右眼闭合",
        "eyeWideLeft": "左眼睁大", "eyeWideRight": "右眼睁大",
        "eyeSquintLeft": "左眼眯", "eyeSquintRight": "右眼眯",
        "eyeLookUpLeft": "左眼上看", "eyeLookUpRight": "右眼上看",
        "eyeLookDownLeft": "左眼下看", "eyeLookDownRight": "右眼下看",
        "eyeLookInLeft": "左眼内看", "eyeLookInRight": "右眼内看",
        "eyeLookOutLeft": "左眼外看", "eyeLookOutRight": "右眼外看",
        "browDownLeft": "皱眉·左", "browDownRight": "皱眉·右",
        "browInnerUp": "挑眉·内", "browOuterUpLeft": "挑眉·左", "browOuterUpRight": "挑眉·右",
        "cheekPuff": "鼓腮", "cheekSquintLeft": "脸颊收紧·左", "cheekSquintRight": "脸颊收紧·右",
        "noseSneerLeft": "皱鼻·左", "noseSneerRight": "皱鼻·右"
    ]

    init(model: AppModel) {
        self.model = model
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black

        previewHost.backgroundColor = .black
        previewHost.isUserInteractionEnabled = false
        view.addSubview(previewHost)

        overlayView.backgroundColor = .clear
        overlayView.isUserInteractionEnabled = false
        view.addSubview(overlayView)

        setupOverlayLayers()
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        cachedSize = view.bounds.size
        previewHost.frame = view.bounds
        overlayView.frame = view.bounds
        previewLayer?.frame = previewHost.bounds
        arView?.frame = previewHost.bounds
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        for (_, layer) in shapeLayers {
            layer.frame = overlayView.bounds
        }
        meshLayer?.frame = overlayView.bounds
        CATransaction.commit()
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        if !didStart {
            didStart = true
            requestCameraPermissionAndStart()
        }
    }

    // MARK: - 叠加图层

    private func setupOverlayLayers() {
        let specs: [(String, UIColor, CGFloat)] = [
            ("face", Self.colorFace, 2.0),
            ("forehead", Self.colorForehead, 2.2),
            ("left_brow", Self.colorBrow, 2.4),
            ("right_brow", Self.colorBrow, 2.4),
            ("left_eye", Self.colorEye, 2.2),
            ("right_eye", Self.colorEye, 2.2),
            ("nose", Self.colorNose, 2.2),
            ("mouth", Self.colorMouth, 2.4)
        ]
        for (name, color, width) in specs {
            let layer = CAShapeLayer()
            layer.fillColor = nil
            layer.strokeColor = color.cgColor
            layer.lineWidth = width
            layer.lineCap = .round
            layer.lineJoin = .round
            layer.isHidden = true
            overlayView.layer.addSublayer(layer)
            shapeLayers[name] = layer
        }

        let mesh = CAShapeLayer()
        mesh.fillColor = nil
        mesh.strokeColor = Self.colorEye.cgColor
        mesh.lineWidth = 1.3
        mesh.lineCap = .round
        mesh.lineJoin = .round
        mesh.isHidden = true
        overlayView.layer.addSublayer(mesh)
        meshLayer = mesh

        let labelDefs: [(String, String, UIColor)] = [
            ("forehead", "额头", Self.colorForehead),
            ("left_brow", "眉毛", Self.colorBrow),
            ("right_brow", "眉毛", Self.colorBrow),
            ("left_eye", "眼睛", Self.colorEye),
            ("right_eye", "眼睛", Self.colorEye),
            ("nose", "鼻子", Self.colorNose),
            ("mouth", "嘴巴", Self.colorMouth)
        ]
        for (name, text, color) in labelDefs {
            let label = UILabel()
            label.text = text
            label.textColor = .black
            label.font = .boldSystemFont(ofSize: 10)
            label.textAlignment = .center
            label.backgroundColor = color
            label.layer.cornerRadius = 3
            label.layer.masksToBounds = true
            label.isHidden = true
            overlayView.addSubview(label)
            featureLabels[name] = label
        }
    }

    private func hideBackOverlays() {
        for (_, layer) in shapeLayers {
            layer.isHidden = true
            layer.path = nil
        }
        for (_, label) in featureLabels {
            label.isHidden = true
        }
    }

    private func publishStatus(_ text: String?) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            if self.model?.statusText != text {
                self.model?.statusText = text
            }
        }
    }

    // MARK: - 相机权限 & 后置摄像头

    private func requestCameraPermissionAndStart() {
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized:
            startBackCamera()
        case .notDetermined:
            AVCaptureDevice.requestAccess(for: .video) { [weak self] granted in
                DispatchQueue.main.async {
                    guard let self = self else { return }
                    if granted {
                        self.startBackCamera()
                    } else {
                        self.model?.statusText = "未授权相机：请到 设置 → DSH 视觉 打开相机权限"
                    }
                }
            }
        default:
            model?.statusText = "相机权限被拒绝：请到 设置 → DSH 视觉 打开相机权限"
        }
    }

    private func startBackCamera() {
        guard !backRunning else { return }
        session.beginConfiguration()
        if session.canSetSessionPreset(.hd1280x720) {
            session.sessionPreset = .hd1280x720
        }
        guard let device = AVCaptureDevice.default(.builtInWideAngleCamera, for: .video, position: .back)
                ?? AVCaptureDevice.default(for: .video),
              let input = try? AVCaptureDeviceInput(device: device),
              session.canAddInput(input) else {
            session.commitConfiguration()
            model?.statusText = "无法打开后置摄像头"
            return
        }
        session.addInput(input)

        let output = AVCaptureVideoDataOutput()
        output.alwaysDiscardsLateVideoFrames = true
        guard session.canAddOutput(output) else {
            session.commitConfiguration()
            model?.statusText = "无法添加视频输出"
            return
        }
        session.addOutput(output)
        output.setSampleBufferDelegate(self, queue: videoQueue)

        if previewLayer == nil {
            let layer = AVCaptureVideoPreviewLayer(session: session)
            layer.videoGravity = .resizeAspectFill
            layer.frame = previewHost.bounds
            previewHost.layer.addSublayer(layer)
            previewLayer = layer
        }
        session.commitConfiguration()
        configurePreviewRotation()

        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            self?.session.startRunning()
        }
        backRunning = true
    }

    private func configurePreviewRotation() {
        guard let conn = previewLayer?.connection else { return }
        if conn.isVideoRotationAngleSupported(90) {
            conn.videoRotationAngle = 90
        } else if conn.isVideoOrientationSupported {
            conn.videoOrientation = .portrait
        }
        if conn.isVideoMirroringSupported {
            conn.automaticallyAdjustsVideoMirroring = false
            conn.isVideoMirrored = false
        }
    }

    // MARK: - 前置/后置切换

    func switchCamera() {
        if Thread.isMainThread {
            doSwitchCamera()
        } else {
            DispatchQueue.main.async { [weak self] in self?.doSwitchCamera() }
        }
    }

    private func doSwitchCamera() {
        if arRunning {
            leaveAR()
        } else {
            enterAR()
        }
    }

    func toggleMesh() {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            self.showMesh.toggle()
            self.model?.showMesh = self.showMesh
            if !self.showMesh {
                self.meshLayer?.isHidden = true
            }
            self.lastARStatus = nil
        }
    }

    private func setupARView() {
        let v = ARSCNView(frame: previewHost.bounds)
        v.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        v.backgroundColor = .black
        v.scene = SCNScene()
        v.delegate = self
        v.isHidden = true
        v.isUserInteractionEnabled = false
        previewHost.addSubview(v)
        arView = v
    }

    private func enterAR() {
        guard ARFaceTrackingConfiguration.isSupported else {
            publishStatus("当前设备不支持 ARKit 人脸追踪（需要原深感前置摄像头）")
            return
        }
        if backRunning {
            session.stopRunning()
            backRunning = false
        }
        previewLayer?.isHidden = true
        hideBackOverlays()
        if arView == nil {
            setupARView()
        }
        guard let arView = arView else { return }
        arView.isHidden = false
        let config = ARFaceTrackingConfiguration()
        config.maximumNumberOfTrackedFaces = 1
        arView.session.run(config, options: [])
        arRunning = true
        meshLayer?.isHidden = !showMesh
        arFpsCount = 0
        arFpsWindowStart = CACurrentMediaTime()
        arFpsLatest = 0
        lastARStatus = nil
        lastARDiagTime = 0
        model?.statusText = nil
        model?.fps = 0
        model?.mode = .frontAR
        model?.showMesh = showMesh
    }

    private func leaveAR() {
        arView?.session.pause()
        arView?.isHidden = true
        meshLayer?.isHidden = true
        meshLayer?.path = nil
        arRunning = false
        previewLayer?.isHidden = false
        configurePreviewRotation()
        if !session.inputs.isEmpty {
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                self?.session.startRunning()
            }
            backRunning = true
        }
        hideBackOverlays()
        model?.statusText = nil
        model?.fps = 0
        model?.mode = .backVision
        backStatusKey = "__reset__"
    }

    // MARK: - 后置摄像头：AVCaptureVideoDataOutputSampleBufferDelegate

    func captureOutput(_ output: AVCaptureOutput, didOutput sampleBuffer: CMSampleBuffer, from connection: AVCaptureConnection) {
        guard backRunning, !arRunning else { return }
        guard let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }

        let now = CACurrentMediaTime()
        let faceRequest = VNDetectFaceLandmarksRequest()
        var requests: [VNRequest] = [faceRequest]
        var classifyRequest: VNClassifyImageRequest?
        if now - lastClassifyTime >= 1.5 {
            lastClassifyTime = now
            let cr = VNClassifyImageRequest()
            requests.append(cr)
            classifyRequest = cr
        }

        let handler = VNImageRequestHandler(cvPixelBuffer: pixelBuffer, orientation: .right, options: [:])
        do {
            try handler.perform(requests)
        } catch {
            return
        }

        // FPS（每秒刷新）
        backFpsCount += 1
        let elapsed = now - backFpsWindowStart
        if elapsed >= 1.0 {
            backFpsLatest = Double(backFpsCount) / elapsed
            backFpsCount = 0
            backFpsWindowStart = now
            let fps = backFpsLatest
            DispatchQueue.main.async { [weak self] in
                guard let self = self, self.backRunning, !self.arRunning else { return }
                self.model?.fps = fps
            }
        }

        let rawW = CVPixelBufferGetWidth(pixelBuffer)
        let rawH = CVPixelBufferGetHeight(pixelBuffer)
        let upW = rawW >= rawH ? CGFloat(rawH) : CGFloat(rawW)
        let upH = rawW >= rawH ? CGFloat(rawW) : CGFloat(rawH)
        let W = cachedSize.width
        let H = cachedSize.height
        let scale = max(W / upW, H / upH)
        let dispW = upW * scale
        let dispH = upH * scale
        let offX = (W - dispW) / 2.0
        let offY = (H - dispH) / 2.0

        // 物体分类
        var objectText = lastBackObject
        if let cr = classifyRequest {
            let obs = (cr.results as? [VNClassificationObservation]) ?? []
            var newText: String? = nil
            if let top = obs.max(by: { $0.confidence < $1.confidence }), top.confidence >= 0.30 {
                let zh = Self.zhObject(top.identifier)
                newText = "物体: " + zh + " " + String(Int(round(Float(top.confidence) * 100))) + "%"
            }
            lastBackObject = newText
            objectText = newText
        }

        // 只取最大的人脸
        let faces = (faceRequest.results as? [VNFaceObservation]) ?? []
        guard let mainFace = faces.max(by: { ($0.boundingBox.width * $0.boundingBox.height) < ($1.boundingBox.width * $1.boundingBox.height) }) else {
            DispatchQueue.main.async { [weak self] in
                guard let self = self, self.backRunning, !self.arRunning else { return }
                self.hideBackOverlays()
                self.publishBackStatus(objectText, key: objectText ?? "none")
            }
            return
        }

        let bb = mainFace.boundingBox
        func toView(_ px: CGFloat, _ py: CGFloat) -> CGPoint {
            let xn = bb.minX + px * bb.width
            let yn = bb.minY + py * bb.height
            return CGPoint(x: offX + xn * dispW, y: offY + (1.0 - yn) * dispH)
        }
        func normPoints(_ region: VNFaceLandmarkRegion2D?) -> [CGPoint] {
            guard let region = region, region.pointCount > 0 else { return [] }
            let ptr = region.normalizedPoints
            var out: [CGPoint] = []
            out.reserveCapacity(region.pointCount)
            for i in 0..<region.pointCount {
                out.append(CGPoint(x: CGFloat(ptr[i].x), y: CGFloat(ptr[i].y)))
            }
            return out
        }
        var features: [String: [CGPoint]] = [:]
        var browNorm: [CGPoint] = []
        if let lm = mainFace.landmarks {
            let leftBrow = normPoints(lm.leftEyebrow)
            let rightBrow = normPoints(lm.rightEyebrow)
            browNorm = leftBrow + rightBrow
            features["left_brow"] = leftBrow.map { toView($0.x, $0.y) }
            features["right_brow"] = rightBrow.map { toView($0.x, $0.y) }
            features["left_eye"] = normPoints(lm.leftEye).map { toView($0.x, $0.y) }
            features["right_eye"] = normPoints(lm.rightEye).map { toView($0.x, $0.y) }
            let nose = normPoints(lm.nose)
            let crest = normPoints(lm.noseCrest)
            features["nose"] = (nose.isEmpty ? crest : nose).map { toView($0.x, $0.y) }
            var mouth = normPoints(lm.outerLips)
            if mouth.isEmpty { mouth = normPoints(lm.innerLips) }
            features["mouth"] = mouth.map { toView($0.x, $0.y) }
        }
        // 额头区域：由眉毛推算
        var fx0: CGFloat = 0.25
        var fx1: CGFloat = 0.75
        var fy0: CGFloat = 0.72
        var fy1: CGFloat = 0.975
        if !browNorm.isEmpty {
            let xs = browNorm.map { $0.x }
            let ys = browNorm.map { $0.y }
            fx0 = (xs.min() ?? 0.25) + 0.02
            fx1 = (xs.max() ?? 0.75) - 0.02
            fy0 = (ys.max() ?? 0.72) + 0.03
            if fx1 - fx0 < 0.15 { fx0 = 0.25; fx1 = 0.75 }
            if fy1 - fy0 < 0.10 { fy0 = min(max(fy0, 0.70), 0.86); fy1 = 0.975 }
            fx0 = max(0.05, fx0)
            fx1 = min(0.95, fx1)
        }
        let foreheadNorm = [CGPoint(x: fx0, y: fy0), CGPoint(x: fx1, y: fy0), CGPoint(x: fx1 - 0.05, y: fy1), CGPoint(x: fx0 + 0.05, y: fy1)]
        features["forehead"] = foreheadNorm.map { toView($0.x, $0.y) }

        let faceRect = CGRect(
            x: offX + bb.minX * dispW,
            y: offY + (1.0 - bb.maxY) * dispH,
            width: bb.width * dispW,
            height: bb.height * dispH
        )

        var status = "主要人脸已标注（眼 / 眉 / 鼻 / 嘴 / 额头）"
        if let obj = objectText {
            status = "主要人脸已标注 · " + obj
        }

        DispatchQueue.main.async { [weak self] in
            guard let self = self, self.backRunning, !self.arRunning else { return }
            self.drawBackOverlays(faceRect: faceRect, features: features)
            self.publishBackStatus(status, key: status)
        }
    }

    private func publishBackStatus(_ text: String?, key: String) {
        guard backStatusKey != key else { return }
        backStatusKey = key
        if model?.statusText != text {
            model?.statusText = text
        }
    }

    private static func zhObject(_ identifier: String) -> String {
        let key = identifier.lowercased().replacingOccurrences(of: "_", with: " ")
        if let exact = objectNamesZH[key] { return exact }
        for (k, v) in objectNamesZH where key.contains(k) {
            return v
        }
        return identifier
    }

    private func drawBackOverlays(faceRect: CGRect, features: [String: [CGPoint]]) {
        func path(_ points: [CGPoint], closed: Bool) -> CGPath? {
            guard points.count >= 2 else { return nil }
            let p = UIBezierPath()
            p.move(to: points[0])
            for pt in points.dropFirst() {
                p.addLine(to: pt)
            }
            if closed { p.close() }
            return p.cgPath
        }

        if let face = shapeLayers["face"] {
            let pts = [
                CGPoint(x: faceRect.minX, y: faceRect.minY),
                CGPoint(x: faceRect.maxX, y: faceRect.minY),
                CGPoint(x: faceRect.maxX, y: faceRect.maxY),
                CGPoint(x: faceRect.minX, y: faceRect.maxY)
            ]
            face.path = path(pts, closed: true)
            face.isHidden = face.path == nil
        }
        for name in ["forehead", "left_brow", "right_brow", "left_eye", "right_eye", "nose", "mouth"] {
            guard let layer = shapeLayers[name] else { continue }
            let pts = features[name] ?? []
            let closed = !(name == "left_brow" || name == "right_brow" || name == "nose")
            let p = path(pts, closed: closed)
            layer.path = p
            layer.isHidden = (p == nil)
        }

        let W = overlayView.bounds.width
        for (name, label) in featureLabels {
            guard let pts = features[name], !pts.isEmpty else {
                label.isHidden = true
                continue
            }
            let xs = pts.map { $0.x }
            let ys = pts.map { $0.y }
            let cx = xs.reduce(0, +) / CGFloat(xs.count)
            let cy = ys.reduce(0, +) / CGFloat(ys.count)
            let lw: CGFloat = 30
            let lh: CGFloat = 15
            var ly = cy - lh / 2
            if name == "forehead" || name == "left_brow" || name == "right_brow" || name == "left_eye" || name == "right_eye" {
                ly = (ys.min() ?? cy) - lh - 1
            } else if name == "mouth" {
                ly = (ys.max() ?? cy) + 1
            }
            var lx = cx - lw / 2
            if lx < 4 { lx = 4 }
            if lx + lw > W - 4 { lx = W - 4 - lw }
            if ly < 92 { ly = (name == "forehead") ? (ys.min() ?? 92) : 92 }
            label.frame = CGRect(x: lx, y: ly, width: lw, height: lh)
            label.isHidden = false
        }
    }

    // MARK: - ARKit TrueDepth 人脸网格（前置）：ARSCNViewDelegate

    @objc func renderer(_ renderer: SCNSceneRenderer, updateAtTime time: TimeInterval) {
        guard arRunning else { return }
        let now = CACurrentMediaTime()
        arFpsCount += 1
        let elapsed = now - arFpsWindowStart
        if elapsed >= 1.0 {
            arFpsLatest = Double(arFpsCount) / elapsed
            arFpsCount = 0
            arFpsWindowStart = now
            let fps = arFpsLatest
            DispatchQueue.main.async { [weak self] in
                guard let self = self, self.arRunning else { return }
                self.model?.fps = fps
            }
        }

        guard let frame = arView?.session.currentFrame else { return }
        guard let anchor = frame.anchors.compactMap({ $0 as? ARFaceAnchor }).first else {
            if lastARStatus != nil {
                lastARStatus = nil
                DispatchQueue.main.async { [weak self] in
                    guard let self = self else { return }
                    self.meshLayer?.isHidden = true
                    if self.arRunning, self.model?.statusText != nil {
                        self.model?.statusText = nil
                    }
                }
            } else {
                DispatchQueue.main.async { [weak self] in
                    guard let self = self else { return }
                    self.meshLayer?.isHidden = true
                }
            }
            return
        }

        let exprText = arExpressionText(anchor)

        if !showMesh {
            let status = "3D 网格预览已关闭 · 表情: \(exprText)"
            if lastARStatus != status {
                lastARStatus = status
                DispatchQueue.main.async { [weak self] in
                    guard let self = self, self.arRunning else { return }
                    self.meshLayer?.isHidden = true
                    if self.model?.statusText != status { self.model?.statusText = status }
                }
            }
            return
        }

        let geometry = anchor.geometry
        let vertexCount = geometry.vertexCount
        let vertices = geometry.vertices
        let transform = anchor.transform
        let camera = frame.camera
        let viewSize = cachedSize

        var projected: [CGPoint?] = []
        projected.reserveCapacity(vertexCount)
        for i in 0..<vertexCount {
            let v = vertices[i]
            let local = SIMD4<Float>(v.x, v.y, v.z, 1)
            let world = transform * local
            let p = camera.projectPoint(SIMD3<Float>(world.x, world.y, world.z), orientation: .portrait, viewportSize: viewSize)
            if p.z.isFinite && p.x.isFinite && p.y.isFinite && p.x > -2000 && p.x < 6000 && p.y > -2000 && p.y < 6000 {
                projected.append(CGPoint(x: CGFloat(p.x), y: CGFloat(p.y)))
            } else {
                projected.append(nil)
            }
        }

        if arEdges == nil {
            arEdges = buildAREdges(geometry)
        }
        let edges = arEdges ?? []
        let path = UIBezierPath()
        var drawnEdges = 0
        for (a, b) in edges {
            if a >= projected.count || b >= projected.count { continue }
            guard let pa = projected[a], let pb = projected[b] else { continue }
            path.move(to: pa)
            path.addLine(to: pb)
            drawnEdges += 1
        }

        if now - lastARDiagTime > 1.5 {
            lastARDiagTime = now
            let validCount = projected.compactMap { $0 }.count
            if let first = projected.first, let first = first {
                print("AR diag: valid=\(validCount)/\(vertexCount) drawn=\(drawnEdges)/\(edges.count) first=(\(first.x),\(first.y)) view=\(viewSize.width)x\(viewSize.height)")
            } else {
                print("AR diag: valid=\(validCount)/\(vertexCount) drawn=\(drawnEdges)/\(edges.count)")
            }
        }

        let cg = path.cgPath
        let status = "3D 网格 \(vertexCount) 点 · 表情: \(exprText)"
        DispatchQueue.main.async { [weak self] in
            guard let self = self, self.arRunning, self.showMesh else { return }
            self.meshLayer?.path = cg
            self.meshLayer?.isHidden = false
        }
        if lastARStatus != status {
            lastARStatus = status
            DispatchQueue.main.async { [weak self] in
                guard let self = self, self.arRunning else { return }
                if self.model?.statusText != status { self.model?.statusText = status }
            }
        }
    }

    private func buildAREdges(_ geometry: ARFaceGeometry) -> [(Int, Int)] {
        let count = geometry.triangleCount
        guard count > 0 else { return [] }
        let idx = geometry.triangleIndices
        var edges = Set<UInt64>()
        func add(_ x: Int, _ y: Int) {
            let lo = UInt64(min(x, y))
            let hi = UInt64(max(x, y))
            edges.insert((lo << 32) | hi)
        }
        for i in 0..<count {
            let a = Int(idx[3 * i])
            let b = Int(idx[3 * i + 1])
            let c = Int(idx[3 * i + 2])
            if a < 0 || b < 0 || c < 0 { continue }
            add(a, b)
            add(b, c)
            add(a, c)
        }
        return edges.map { (Int($0 >> 32), Int($0 & 0xffff_ffff)) }
    }

    private func arExpressionText(_ anchor: ARFaceAnchor) -> String {
        var active: [(Float, String)] = []
        for (loc, num) in anchor.blendShapes {
            let v = num.floatValue
            if v >= 0.12 {
                active.append((v, loc.rawValue))
            }
        }
        if active.isEmpty {
            return "自然"
        }
        active.sort { $0.0 > $1.0 }
        return active.prefix(3).map { item in
            let zh = Self.blendZH[item.1] ?? item.1
            return zh + " " + String(format: "%.2f", item.0)
        }.joined(separator: " · ")
    }
}
