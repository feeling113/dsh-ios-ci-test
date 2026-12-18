"""
DSH Hello - 实时摄像头 + 端侧 AI 人脸特征 / 物体识别演示（iOS）。

功能：
  - 后置/前置摄像头实时画面，右上角“切换镜头”按钮
  - Vision 人脸特征点：眼睛、眉毛、鼻子、嘴巴，以及根据眉骨推算的额头区域
  - 只处理画面中最大的一张人脸（主要人脸），其他脸忽略
  - 人脸特征直接叠加在相机画面上；没有检测到人脸/物体时保持纯净视频画面
  - 顶部实时显示检测帧率（FPS）；底部显示物体分类结果（有才显示）
"""

from __future__ import annotations

import ctypes
import time
from ctypes import (
    POINTER,
    Structure,
    c_bool,
    c_char_p,
    c_double,
    c_size_t,
    c_void_p,
)

import toga
from toga.style import Pack
from toga.style.pack import COLUMN
from rubicon.objc import (
    CGPointMake,
    CGRectMake,
    SEL,
    Block,
    NSObject,
    ObjCClass,
    ObjCInstance,
    ObjCProtocol,
    objc_method,
)

APP_INSTANCE = None


def _load_framework(name: str):
    path = f"/System/Library/Frameworks/{name}.framework/{name}"
    try:
        return ctypes.CDLL(path)
    except OSError:
        try:
            return ctypes.CDLL(None)
        except OSError:
            return None


_AVFoundation = _load_framework("AVFoundation")
_Vision = _load_framework("Vision")
_CoreMedia = _load_framework("CoreMedia")
_CoreVideo = _load_framework("CoreVideo")
_QuartzCore = _load_framework("QuartzCore")

_libc = ctypes.CDLL(None)
_libc.dispatch_queue_create.argtypes = [c_char_p, c_void_p]
_libc.dispatch_queue_create.restype = c_void_p

if _CoreMedia is not None:
    _CoreMedia.CMSampleBufferGetImageBuffer.argtypes = [c_void_p]
    _CoreMedia.CMSampleBufferGetImageBuffer.restype = c_void_p

if _CoreVideo is not None:
    _CoreVideo.CVPixelBufferGetWidth.argtypes = [c_void_p]
    _CoreVideo.CVPixelBufferGetWidth.restype = c_size_t
    _CoreVideo.CVPixelBufferGetHeight.argtypes = [c_void_p]
    _CoreVideo.CVPixelBufferGetHeight.restype = c_size_t

try:
    _libobjc = ctypes.CDLL(None)
    _libobjc.objc_autoreleasePoolPush.restype = c_void_p
    _libobjc.objc_autoreleasePoolPop.argtypes = [c_void_p]
    _HAS_POOL = True
except Exception:
    _HAS_POOL = False


class _CGPoint(Structure):
    _fields_ = [("x", c_double), ("y", c_double)]


UIView = ObjCClass("UIView")
UILabel = ObjCClass("UILabel")
UIButton = ObjCClass("UIButton")
UIColor = ObjCClass("UIColor")
UIFont = ObjCClass("UIFont")
CAShapeLayer = ObjCClass("CAShapeLayer")
UIBezierPath = ObjCClass("UIBezierPath")
NSOperationQueue = ObjCClass("NSOperationQueue")

AVCaptureSession = ObjCClass("AVCaptureSession")
AVCaptureDevice = ObjCClass("AVCaptureDevice")
AVCaptureDeviceInput = ObjCClass("AVCaptureDeviceInput")
AVCaptureVideoDataOutput = ObjCClass("AVCaptureVideoDataOutput")
AVCaptureVideoPreviewLayer = ObjCClass("AVCaptureVideoPreviewLayer")
AVCaptureVideoDataOutputSampleBufferDelegate = ObjCProtocol(
    "AVCaptureVideoDataOutputSampleBufferDelegate"
)

VNImageRequestHandler = ObjCClass("VNImageRequestHandler")
VNDetectFaceLandmarksRequest = ObjCClass("VNDetectFaceLandmarksRequest")
VNClassifyImageRequest = ObjCClass("VNClassifyImageRequest")


OBJECT_NAMES_ZH = {
    "person": "人", "people": "人", "human": "人", "face": "人脸",
    "dog": "狗", "puppy": "小狗", "cat": "猫", "kitten": "小猫", "bird": "鸟",
    "fish": "鱼", "horse": "马", "animal": "动物",
    "car": "汽车", "automobile": "汽车", "bus": "公交车", "truck": "卡车",
    "bicycle": "自行车", "motorcycle": "摩托车", "train": "火车", "airplane": "飞机",
    "boat": "船", "vehicle": "交通工具",
    "bottle": "瓶子", "cup": "杯子", "mug": "马克杯", "glass": "玻璃杯",
    "bowl": "碗", "plate": "盘子", "fork": "叉子", "knife": "刀", "spoon": "勺子",
    "food": "食物", "fruit": "水果", "vegetable": "蔬菜", "pizza": "披萨",
    "bread": "面包", "cake": "蛋糕", "coffee": "咖啡", "drink": "饮料",
    "apple": "苹果", "banana": "香蕉", "orange": "橙子", "sandwich": "三明治",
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
    "sign": "标志", "wall": "墙", "floor": "地板", "ceiling": "天花板",
}

FEATURE_LABELS = {
    "forehead": "额头",
    "left_brow": "眉毛",
    "right_brow": "眉毛",
    "left_eye": "眼睛",
    "right_eye": "眼睛",
    "nose": "鼻子",
    "mouth": "嘴巴",
}


def _resolve(value):
    """ObjC getter 可能是属性（返回实例）或零参方法（返回 ObjCBoundMethod）。"""
    return value() if callable(value) else value


def _rgba(r: float, g: float, b: float, a: float = 1.0):
    return UIColor.colorWithRed_green_blue_alpha_(r, g, b, a)


def _zh_object(identifier: str) -> str:
    key = (identifier or "").strip().lower().replace("_", " ")
    if key in OBJECT_NAMES_ZH:
        return OBJECT_NAMES_ZH[key]
    for k, v in OBJECT_NAMES_ZH.items():
        if k in key:
            return v
    return identifier or "未知"


class _FrameDelegate(NSObject, protocols=[AVCaptureVideoDataOutputSampleBufferDelegate]):
    @objc_method
    def captureOutput_didOutputSampleBuffer_fromConnection_(
        self, output, sample_buffer: c_void_p, connection
    ) -> None:
        app = APP_INSTANCE
        if app is not None:
            app._on_video_frame(sample_buffer)


class _ButtonTarget(NSObject):
    @objc_method
    def onSwitch_(self, sender) -> None:
        app = APP_INSTANCE
        if app is not None:
            app._switch_camera()


class DSHHello(toga.App):
    def startup(self):
        global APP_INSTANCE
        APP_INSTANCE = self

        self._pending = None
        self._ui_scheduled = False
        self._last_cls_time = time.monotonic()
        self._last_object = None
        self._last_status_text = None
        self._status_visible = True
        self._fps_count = 0
        self._fps_window_start = time.monotonic()
        self._fps_latest = 0.0
        self._last_header_text = None

        self._using_front = False
        self._mirrored = False
        self._input = None
        self._session = None
        self._output = None
        self._preview = None
        self._queue = None
        self._delegate = None
        self._permission_block = None
        self._pending_block = None
        self._root_view = None
        self._header = None
        self._status = None
        self._switch_button = None
        self._switch_target = None
        self._shapes = {}
        self._feature_labels = {}
        self._colors_cg = {}

        self._fallback_label = toga.Label("正在启动 AI 视觉识别…", style=Pack(margin=24))
        base = toga.Box(style=Pack(direction=COLUMN, margin=16, gap=8))
        base.add(self._fallback_label)
        self.main_window = toga.MainWindow(title=self.formal_name)
        self.main_window.content = base
        self.main_window.show()

        try:
            self._setup_native_camera()
        except Exception as exc:
            msg = f"摄像头界面初始化失败: {exc!r}"
            self._fallback_label.text = msg
            print(msg, flush=True)
            try:
                self._set_status(msg)
            except Exception:
                pass

    def _setup_native_camera(self):
        uiwin = self.main_window._impl.native
        bounds = uiwin.bounds
        W = float(bounds.size.width)
        H = float(bounds.size.height)
        self._W, self._H = W, H

        ui_black = _resolve(UIColor.blackColor)
        ui_white = _resolve(UIColor.whiteColor)
        ui_clear = _resolve(UIColor.clearColor)
        self._ui_black, self._ui_white, self._ui_clear = ui_black, ui_white, ui_clear

        root = UIView.alloc().initWithFrame_(bounds)
        root.backgroundColor = ui_black
        root.autoresizingMask = 18
        uiwin.addSubview_(root)
        self._root_view = root

        header = UILabel.alloc().initWithFrame_(CGRectMake(12.0, 54.0, W - 132.0, 34.0))
        header.text = "AI 视觉识别 · 检测 -- 帧/秒"
        header.textColor = ui_white
        header.backgroundColor = _rgba(0.0, 0.0, 0.0, 0.55)
        header.textAlignment = 1
        header.font = UIFont.boldSystemFontOfSize_(14.5)
        header.adjustsFontSizeToFitWidth = True
        header.minimumScaleFactor = 0.7
        header.layer.cornerRadius = 8.0
        header.layer.masksToBounds = True
        root.addSubview_(header)
        self._header = header

        btn_w = 104.0
        button = UIButton.alloc().initWithFrame_(CGRectMake(W - 12.0 - btn_w, 54.0, btn_w, 34.0))
        button.setTitle("切换镜头", forState=0)
        button.setTitleColor(ui_white, forState=0)
        button.titleLabel.font = UIFont.boldSystemFontOfSize_(14.0)
        button.backgroundColor = _rgba(0.0, 0.0, 0.0, 0.55)
        button.layer.cornerRadius = 8.0
        button.layer.masksToBounds = True
        self._switch_target = _ButtonTarget.alloc().init()
        button.addTarget(self._switch_target, action=SEL("onSwitch:"), forControlEvents=64)
        root.addSubview_(button)
        self._switch_button = button

        status = UILabel.alloc().initWithFrame_(CGRectMake(12.0, H - 112.0, W - 24.0, 40.0))
        status.text = "正在启动摄像头…"
        status.textColor = ui_white
        status.backgroundColor = _rgba(0.0, 0.0, 0.0, 0.55)
        status.textAlignment = 1
        status.numberOfLines = 2
        status.font = UIFont.boldSystemFontOfSize_(14.0)
        status.layer.cornerRadius = 8.0
        status.layer.masksToBounds = True
        root.addSubview_(status)
        self._status = status

        session = AVCaptureSession.alloc().init()
        try:
            session.sessionPreset = "AVCaptureSessionPreset1280x720"
        except Exception:
            pass

        device = self._camera_device(front=False)
        if device is None:
            self._set_status("未找到摄像头设备")
            return

        device_input = AVCaptureDeviceInput.deviceInputWithDevice_error_(device, None)
        if device_input is None:
            self._set_status("无法打开摄像头输入")
            return
        if not session.canAddInput_(device_input):
            self._set_status("无法添加摄像头输入")
            return
        session.addInput_(device_input)
        self._input = device_input

        output = AVCaptureVideoDataOutput.alloc().init()
        output.alwaysDiscardsLateVideoFrames = True
        if not session.canAddOutput_(output):
            self._set_status("无法添加视频输出")
            return
        session.addOutput_(output)

        preview = AVCaptureVideoPreviewLayer.alloc().initWithSession_(session)
        preview.frame = root.bounds
        preview.videoGravity = "AVLayerVideoGravityResizeAspectFill"
        root.layer.insertSublayer_atIndex_(preview, 0)

        queue_ptr = _libc.dispatch_queue_create(b"dshhello.camera.frames", None)
        self._queue = ObjCInstance(queue_ptr)
        self._delegate = _FrameDelegate.alloc().init()
        output.setSampleBufferDelegate_queue_(self._delegate, self._queue)

        self._session = session
        self._output = output
        self._preview = preview

        self._setup_feature_overlays(root)
        self._configure_rotation()

        auth = AVCaptureDevice.authorizationStatusForMediaType_("vide")
        if auth == 3:
            self._start_session()
        elif auth == 0:
            self._set_status("等待相机授权…")
            self._permission_block = Block(self._on_camera_permission, None, c_bool)
            AVCaptureDevice.requestAccessForMediaType_completionHandler_(
                "vide", self._permission_block
            )
        else:
            self._set_status("相机权限被拒绝：请到 设置 → DSH Hello 打开相机权限")

    def _camera_device(self, front: bool):
        """AVCaptureDevicePosition: Back=1, Front=2。"""
        pos = 2 if front else 1
        try:
            device = AVCaptureDevice.defaultDeviceWithDeviceType_mediaType_position_(
                "AVCaptureDeviceTypeBuiltInWideAngleCamera", "vide", pos
            )
            if device is not None:
                return device
        except Exception as exc:
            print(f"camera lookup error: {exc!r}", flush=True)
        if not front:
            try:
                return AVCaptureDevice.defaultDeviceWithMediaType_("vide")
            except Exception:
                return None
        return None

    def _setup_feature_overlays(self, root):
        color_defs = {
            "face": (0.20, 1.00, 0.45, 1.0),
            "forehead": (0.76, 0.42, 1.00, 1.0),
            "brow": (1.00, 0.82, 0.10, 1.0),
            "eye": (0.10, 0.85, 1.00, 1.0),
            "nose": (1.00, 0.55, 0.10, 1.0),
            "mouth": (1.00, 0.25, 0.45, 1.0),
        }
        ui_colors = {}
        for key, (r, g, b, a) in color_defs.items():
            color = _rgba(r, g, b, a)
            ui_colors[key] = color
            self._colors_cg[key] = _resolve(color.CGColor)

        shape_specs = [
            ("face", "face", 2.0),
            ("forehead", "forehead", 2.2),
            ("left_brow", "brow", 2.4),
            ("right_brow", "brow", 2.4),
            ("left_eye", "eye", 2.2),
            ("right_eye", "eye", 2.2),
            ("nose", "nose", 2.2),
            ("mouth", "mouth", 2.4),
        ]
        for idx, (name, color_key, width) in enumerate(shape_specs, start=1):
            shape = CAShapeLayer.alloc().init()
            shape.frame = root.bounds
            shape.fillColor = None
            shape.strokeColor = self._colors_cg[color_key]
            shape.lineWidth = width
            shape.lineCap = "round"
            shape.lineJoin = "round"
            shape.hidden = True
            root.layer.insertSublayer_atIndex_(shape, idx)
            self._shapes[name] = shape

        for name, text in FEATURE_LABELS.items():
            color_key = {
                "forehead": "forehead",
                "left_brow": "brow", "right_brow": "brow",
                "left_eye": "eye", "right_eye": "eye",
                "nose": "nose", "mouth": "mouth",
            }[name]
            label = UILabel.alloc().initWithFrame_(CGRectMake(0.0, 0.0, 30.0, 15.0))
            label.userInteractionEnabled = False
            label.hidden = True
            label.text = text
            label.textColor = _resolve(UIColor.blackColor)
            label.backgroundColor = ui_colors[color_key]
            label.font = UIFont.boldSystemFontOfSize_(10.0)
            label.textAlignment = 1
            label.layer.cornerRadius = 3.0
            label.layer.masksToBounds = True
            root.addSubview_(label)
            self._feature_labels[name] = label

    def _configure_rotation(self):
        """竖屏 90°；前置预览设为镜像并记录，用于叠加坐标翻转。"""
        try:
            if self._preview is None:
                return
            conn = _resolve(self._preview.connection)
            if conn is None:
                return
            try:
                conn.videoRotationAngle = 90.0
            except Exception:
                try:
                    conn.videoOrientation = 1
                except Exception:
                    pass
            mirrored = None
            try:
                conn.automaticallyAdjustsVideoMirroring = False
                conn.videoMirrored = bool(self._using_front)
                mirrored = bool(_resolve(conn.videoMirrored))
            except Exception:
                try:
                    mirrored = bool(_resolve(conn.videoMirrored))
                except Exception:
                    mirrored = None
            if mirrored is None:
                mirrored = bool(self._using_front)
            self._mirrored = mirrored
        except Exception as exc:
            print(f"configure rotation error: {exc!r}", flush=True)

    def _on_camera_permission(self, granted):
        granted = bool(granted)

        def apply():
            if granted:
                self._start_session()
            else:
                self._set_status("未授权相机：请到 设置 → DSH Hello 打开相机权限")

        self._run_on_main(apply)

    def _start_session(self):
        try:
            self._session.startRunning()
            self._configure_rotation()
            self._set_status("识别中… 把镜头对准人脸或物体")
        except Exception as exc:
            self._set_status(f"启动摄像头失败: {exc!r}")

    def _set_status(self, text: str):
        if self._status is not None:
            self._status.text = text
            self._status.hidden = False
            self._status_visible = True
        else:
            try:
                self._fallback_label.text = text
            except Exception:
                pass

    def _switch_camera(self):
        try:
            if self._session is None:
                return
            new_front = not self._using_front
            device = self._camera_device(front=new_front)
            if device is None:
                self._set_status("未找到%s摄像头" % ("前置" if new_front else "后置"))
                return
            new_input = AVCaptureDeviceInput.deviceInputWithDevice_error_(device, None)
            if new_input is None:
                self._set_status("无法切换摄像头")
                return

            session = self._session
            old_input = self._input
            session.beginConfiguration()
            if old_input is not None:
                session.removeInput_(old_input)
            if session.canAddInput_(new_input):
                session.addInput_(new_input)
                self._input = new_input
                self._using_front = new_front
                self._last_object = None
                self._set_status("已切换到%s摄像头" % ("前置" if new_front else "后置"))
            else:
                if old_input is not None and session.canAddInput_(old_input):
                    session.addInput_(old_input)
                self._set_status("无法切换摄像头")
            session.commitConfiguration()
            self._configure_rotation()
        except Exception as exc:
            print(f"switch camera error: {exc!r}", flush=True)
            self._set_status(f"切换摄像头失败: {exc!r}")

    def _run_on_main(self, func):
        try:
            self._pending_block = Block(func, None)
            queue = _resolve(NSOperationQueue.mainQueue)
            queue.addOperationWithBlock_(self._pending_block)
        except Exception as exc:
            print(f"run_on_main failed: {exc!r}", flush=True)

    def _schedule_ui(self):
        if self._ui_scheduled:
            return
        self._ui_scheduled = True
        self._run_on_main(self._apply_pending)

    def _on_video_frame(self, sample_buffer):
        pool_token = None
        if _HAS_POOL:
            try:
                pool_token = _libobjc.objc_autoreleasePoolPush()
            except Exception:
                pool_token = None
        try:
            self._analyze_frame(sample_buffer)
        except Exception as exc:
            print(f"vision error: {exc!r}", flush=True)
            self._pending = {"error": repr(exc)}
            self._schedule_ui()
        finally:
            if pool_token:
                try:
                    _libobjc.objc_autoreleasePoolPop(pool_token)
                except Exception:
                    pass

    @staticmethod
    def _region_norm(region):
        """VNFaceLandmarkRegion2D -> [(x,y)]，归一化在人脸 boundingBox 内。"""
        if region is None:
            return []
        try:
            n = int(_resolve(region.pointCount))
            raw = _resolve(region.normalizedPoints)
            if n <= 0 or not raw:
                return []
            if isinstance(raw, int):
                addr = raw
            else:
                addr = ctypes.cast(raw, c_void_p).value
            if not addr:
                return []
            arr = ctypes.cast(c_void_p(addr), POINTER(_CGPoint))
            return [(float(arr[i].x), float(arr[i].y)) for i in range(n)]
        except Exception:
            return []

    def _analyze_frame(self, sample_buffer):
        pixel_buffer = _CoreMedia.CMSampleBufferGetImageBuffer(sample_buffer)
        if not pixel_buffer:
            return
        raw_w = int(_CoreVideo.CVPixelBufferGetWidth(pixel_buffer))
        raw_h = int(_CoreVideo.CVPixelBufferGetHeight(pixel_buffer))
        if raw_w <= 0 or raw_h <= 0:
            return

        face_req = VNDetectFaceLandmarksRequest.alloc().init()
        requests = [face_req]

        now = time.monotonic()
        cls_req = None
        if now - self._last_cls_time >= 1.5:
            self._last_cls_time = now
            try:
                cls_req = VNClassifyImageRequest.alloc().init()
                requests.append(cls_req)
            except Exception:
                cls_req = None

        handler_alloc = VNImageRequestHandler.alloc()
        init_bound = handler_alloc.initWithCVPixelBuffer_orientation_options_
        pb_type = init_bound.method.method_argtypes[0]
        pb_ptr = ctypes.cast(c_void_p(pixel_buffer), pb_type)
        handler = init_bound(pb_ptr, 6, None)
        handler.performRequests_error_(requests, None)

        # 帧率统计（每秒刷新）
        done_at = time.monotonic()
        self._fps_count += 1
        elapsed = done_at - self._fps_window_start
        if elapsed >= 1.0:
            self._fps_latest = self._fps_count / elapsed
            self._fps_count = 0
            self._fps_window_start = done_at

        if raw_w >= raw_h:
            up_w, up_h = float(raw_h), float(raw_w)
        else:
            up_w, up_h = float(raw_w), float(raw_h)
        W, H = self._W, self._H
        scale = max(W / up_w, H / up_h)
        disp_w, disp_h = up_w * scale, up_h * scale
        off_x, off_y = (W - disp_w) / 2.0, (H - disp_h) / 2.0
        mirror = bool(self._mirrored)

        # 只取面积最大的主要人脸
        obs_list = []
        results = _resolve(face_req.results)
        if results is not None:
            try:
                for obs in results:
                    obs_list.append(obs)
            except Exception:
                obs_list = []

        main_obs = None
        best_area = 0.0
        for obs in obs_list:
            try:
                bb0 = _resolve(obs.boundingBox)
                area = float(bb0.size.width) * float(bb0.size.height)
                if area > best_area:
                    best_area = area
                    main_obs = obs
            except Exception:
                continue

        pending = {
            "has_face": False,
            "face_rect": None,
            "features": {},
            "fps": self._fps_latest,
            "object": self._last_object,
        }

        if main_obs is not None:
            bb = _resolve(main_obs.boundingBox)
            bx = float(bb.origin.x)
            by = float(bb.origin.y)
            bw = float(bb.size.width)
            bh = float(bb.size.height)

            def to_view(px: float, py: float):
                xn = bx + px * bw
                yn = by + py * bh
                vx = off_x + xn * disp_w
                vy = off_y + (1.0 - yn) * disp_h
                if mirror:
                    vx = W - vx
                return (vx, vy)

            def region_view(region):
                return [to_view(px, py) for (px, py) in self._region_norm(region)]

            x0 = off_x + bx * disp_w
            y0 = off_y + (1.0 - (by + bh)) * disp_h
            fw = bw * disp_w
            fh = bh * disp_h
            if mirror:
                x0 = W - x0 - fw
            pending["has_face"] = True
            pending["face_rect"] = (x0, y0, fw, fh)

            features = {}
            lm = _resolve(main_obs.landmarks)
            left_brow_norm = []
            right_brow_norm = []
            if lm is not None:
                left_brow_norm = self._region_norm(_resolve(lm.leftEyebrow))
                right_brow_norm = self._region_norm(_resolve(lm.rightEyebrow))

            # 额头：由眉毛最高点向上推算
            all_brow = left_brow_norm + right_brow_norm
            if all_brow:
                xs = [p[0] for p in all_brow]
                ys = [p[1] for p in all_brow]
                fx0, fx1 = min(xs) + 0.02, max(xs) - 0.02
                fy0 = max(ys) + 0.03
                fy1 = 0.975
                if fx1 - fx0 < 0.15:
                    fx0, fx1 = 0.25, 0.75
                if fy1 - fy0 < 0.10:
                    fy0 = min(max(fy0, 0.70), 0.86)
                    fy1 = 0.975
                fx0, fx1 = max(0.05, fx0), min(0.95, fx1)
            else:
                fx0, fx1, fy0, fy1 = 0.25, 0.75, 0.72, 0.975
            forehead_norm = [
                (fx0, fy0), (fx1, fy0), (fx1 - 0.05, fy1), (fx0 + 0.05, fy1)
            ]
            features["forehead"] = [to_view(px, py) for (px, py) in forehead_norm]

            if lm is not None:
                features["left_brow"] = region_view(_resolve(lm.leftEyebrow))
                features["right_brow"] = region_view(_resolve(lm.rightEyebrow))
                features["left_eye"] = region_view(_resolve(lm.leftEye))
                features["right_eye"] = region_view(_resolve(lm.rightEye))
                nose_pts = region_view(_resolve(lm.nose))
                nose_crest = region_view(_resolve(lm.noseCrest))
                features["nose"] = nose_pts if nose_pts else nose_crest
                mouth_pts = region_view(_resolve(lm.outerLips))
                if not mouth_pts:
                    mouth_pts = region_view(_resolve(lm.innerLips))
                features["mouth"] = mouth_pts
            pending["features"] = features

        # 物体分类（1.5 秒一次，置信度 >= 0.30 才显示）
        if cls_req is not None:
            try:
                cres = _resolve(cls_req.results)
                new_obj = None
                if cres is not None and int(_resolve(cres.count)) > 0:
                    top = cres[0]
                    ident = str(_resolve(top.identifier))
                    conf = float(_resolve(top.confidence))
                    if conf >= 0.30:
                        new_obj = f"物体: {_zh_object(ident)} {int(round(conf * 100))}%"
                self._last_object = new_obj
                pending["object"] = new_obj
            except Exception as exc:
                print(f"classify error: {exc!r}", flush=True)
                pending["object"] = self._last_object

        self._pending = pending
        self._schedule_ui()

    @staticmethod
    def _path_from_polylines(polylines, close=True):
        path = _resolve(UIBezierPath.bezierPath)
        has_any = False
        for pts in polylines:
            if not pts or len(pts) < 2:
                continue
            has_any = True
            path.moveToPoint_(CGPointMake(pts[0][0], pts[0][1]))
            for x, y in pts[1:]:
                path.addLineToPoint_(CGPointMake(x, y))
            if close:
                path.closePath()
        if not has_any:
            return None
        return _resolve(path.CGPath)

    def _apply_pending(self):
        self._ui_scheduled = False
        pending = self._pending
        self._pending = None
        if pending is None:
            return
        if "error" in pending:
            msg = f"识别出错: {pending['error']}"
            if msg != self._last_status_text:
                self._last_status_text = msg
                self._status.text = msg[:160]
                self._status.hidden = False
                self._status_visible = True
            return

        fps = float(pending.get("fps") or 0.0)
        header_text = (
            f"AI 视觉识别 · 检测 {fps:.1f} 帧/秒" if fps > 0
            else "AI 视觉识别 · 检测 -- 帧/秒"
        )
        if header_text != self._last_header_text:
            self._last_header_text = header_text
            self._header.text = header_text

        has_face = bool(pending.get("has_face"))
        features = pending.get("features") or {}

        for name, shape in self._shapes.items():
            if not has_face:
                if not shape.hidden:
                    shape.hidden = True
                continue
            if name == "face":
                rect = pending.get("face_rect")
                if rect is None:
                    shape.hidden = True
                    continue
                x, y, w, h = rect
                pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
                cg = self._path_from_polylines([pts], close=True)
                if cg is None:
                    shape.hidden = True
                    continue
                shape.path = cg
                shape.hidden = False
            else:
                pts = features.get(name) or []
                close = name not in ("left_brow", "right_brow", "nose")
                cg = self._path_from_polylines([pts], close=close)
                if cg is None:
                    if not shape.hidden:
                        shape.hidden = True
                    continue
                shape.path = cg
                shape.hidden = False

        for name, label in self._feature_labels.items():
            pts = features.get(name) if has_face else None
            if not pts:
                if not label.hidden:
                    label.hidden = True
                continue
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            cx = sum(xs) / len(xs)
            cy = sum(ys) / len(ys)
            lw, lh = 30.0, 15.0
            ly = cy - 7.5
            if name in ("forehead", "left_brow", "right_brow", "left_eye", "right_eye"):
                ly = min(ys) - lh - 1.0
            elif name == "mouth":
                ly = max(ys) + 1.0
            else:
                ly = cy - lh / 2.0
            lx = cx - lw / 2.0
            if lx < 4.0:
                lx = 4.0
            if lx + lw > self._W - 4.0:
                lx = self._W - 4.0 - lw
            if ly < 92.0:
                ly = min(ys) if name == "forehead" else 92.0
            label.frame = CGRectMake(lx, ly, lw, lh)
            label.hidden = False

        obj_text = pending.get("object")
        if has_face and obj_text:
            status = f"主要人脸已标注 · {obj_text}"
        elif has_face:
            status = "主要人脸已标注（眼 / 眉 / 鼻 / 嘴 / 额头）"
        elif obj_text:
            status = obj_text
        else:
            status = None

        if status is None:
            if self._status_visible:
                self._status.hidden = True
                self._status_visible = False
                self._last_status_text = None
        else:
            if (not self._status_visible) or status != self._last_status_text:
                self._status.text = status
                self._status.hidden = False
                self._status_visible = True
                self._last_status_text = status


def main():
    return DSHHello()
