"""
DSH Hello - 实时摄像头 + 端侧 AI 识别（Vision）演示。

链路：
  AVCaptureSession -> AVCaptureVideoPreviewLayer（实时画面）
                   -> AVCaptureVideoDataOutput（后台队列逐帧回调，Python 代理）
                        -> Vision: VNDetectFaceRectanglesRequest（人脸）
                                   VNClassifyImageRequest（物体分类）
                        -> 主线程更新中文标注框 / 状态栏

说明：所有推理都在设备本地由 Vision 完成，Python 只做调度和中文结果展示。
"""

from __future__ import annotations

import ctypes
import time
from ctypes import c_bool, c_char_p, c_size_t, c_void_p

import toga
from toga.style import Pack
from toga.style.pack import COLUMN
from rubicon.objc import (
    Block,
    CGRectMake,
    NSObject,
    ObjCClass,
    ObjCInstance,
    ObjCProtocol,
    objc_method,
)

APP_INSTANCE = None  # 全局引用，供 ObjC 回调访问


# ---------------------------------------------------------------------------
# 先用 dlopen 加载系统框架，ObjCClass(...) 才能按名字找到类
# ---------------------------------------------------------------------------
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

# 帧回调线程里的临时 ObjC 对象用自动释放池包一下
try:
    _libobjc = ctypes.CDLL(None)
    _libobjc.objc_autoreleasePoolPush.restype = c_void_p
    _libobjc.objc_autoreleasePoolPop.argtypes = [c_void_p]
    _HAS_POOL = True
except Exception:  # pragma: no cover
    _HAS_POOL = False


# ---------------------------------------------------------------------------
# ObjC 类 / 协议
# ---------------------------------------------------------------------------
UIView = ObjCClass("UIView")
UILabel = ObjCClass("UILabel")
UIColor = ObjCClass("UIColor")
UIFont = ObjCClass("UIFont")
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
VNDetectFaceRectanglesRequest = ObjCClass("VNDetectFaceRectanglesRequest")
VNClassifyImageRequest = ObjCClass("VNClassifyImageRequest")


# VNClassifyImageRequest 的常用英文标签 -> 中文（没收录的显示英文原名）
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


def _zh_object(identifier: str) -> str:
    key = (identifier or "").strip().lower().replace("_", " ")
    if key in OBJECT_NAMES_ZH:
        return OBJECT_NAMES_ZH[key]
    for k, v in OBJECT_NAMES_ZH.items():
        if k in key:
            return v
    return identifier or "未知"


def _resolve(value):
    """Class getters may be ObjC properties (wrapped instance) or zero-arg methods (ObjCBoundMethod)."""
    return value() if callable(value) else value


def _face_hint(bb, conf: float) -> tuple[str, bool]:
    """根据人脸框大小/位置给出中文提示。返回 (文本, 是否正常)。"""
    bw = float(bb.size.width)
    cx = float(bb.origin.x) + bw / 2.0
    pct = int(round(max(0.0, min(1.0, conf)) * 100))
    if bw < 0.16:
        return f"人脸偏小 · {pct}%", False
    if bw > 0.62:
        return f"人脸过近 · {pct}%", False
    if abs(cx - 0.5) > 0.22:
        return f"请居中 · {pct}%", False
    return f"人脸 · {pct}%", True


class _FrameDelegate(NSObject, protocols=[AVCaptureVideoDataOutputSampleBufferDelegate]):
    """AVCaptureVideoDataOutputSampleBufferDelegate 的 Python 实现。"""

    @objc_method
    def captureOutput_didOutputSampleBuffer_fromConnection_(
        self, output, sample_buffer: c_void_p, connection
    ) -> None:
        app = APP_INSTANCE
        if app is not None:
            app._on_video_frame(sample_buffer)


class DSHHello(toga.App):
    def startup(self):
        global APP_INSTANCE
        APP_INSTANCE = self

        self._pending = None
        self._ui_scheduled = False
        self._last_face_time = 0.0
        self._last_cls_time = time.monotonic()
        self._last_object = None
        self._last_status_text = None
        self._box_views = []
        self._box_labels = []
        self._queue = None
        self._delegate = None
        self._session = None
        self._output = None
        self._preview = None
        self._root_view = None
        self._status = None
        self._header = None
        self._pending_block = None

        # 先用 Toga 建一个可见的窗口作兜底（若原生相机界面失败，这里能看到错误文字）
        self._fallback_label = toga.Label("正在启动 AI 视觉识别…", style=Pack(margin=24))
        base = toga.Box(style=Pack(direction=COLUMN, margin=16, gap=8))
        base.add(self._fallback_label)
        self.main_window = toga.MainWindow(title=self.formal_name)
        self.main_window.content = base
        self.main_window.show()

        try:
            self._setup_native_camera()
        except Exception as exc:  # 显示错误而不是黑屏
            msg = f"摄像头界面初始化失败: {exc!r}"
            self._fallback_label.text = msg
            print(msg, flush=True)
            try:
                self._set_status(msg)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # 原生界面
    # ------------------------------------------------------------------
    def _setup_native_camera(self):
        uiwin = self.main_window._impl.native
        bounds = uiwin.bounds
        W = float(bounds.size.width)
        H = float(bounds.size.height)
        self._W, self._H = W, H

        ui_black = _resolve(UIColor.blackColor)
        ui_white = _resolve(UIColor.whiteColor)
        ui_clear = _resolve(UIColor.clearColor)
        ui_green = _resolve(UIColor.systemGreenColor)
        ui_yellow = _resolve(UIColor.systemYellowColor)
        self._ui_black, self._ui_white, self._ui_clear = ui_black, ui_white, ui_clear
        self._ui_green, self._ui_yellow = ui_green, ui_yellow

        root = UIView.alloc().initWithFrame_(bounds)
        root.backgroundColor = ui_black
        root.autoresizingMask = 18  # FlexibleWidth | FlexibleHeight
        uiwin.addSubview_(root)
        self._root_view = root

        # 顶部标题
        header = UILabel.alloc().initWithFrame_(CGRectMake(12.0, 54.0, W - 24.0, 34.0))
        header.text = "AI 视觉识别 · 人脸 / 物体"
        header.textColor = ui_white
        header.backgroundColor = UIColor.colorWithRed_green_blue_alpha_(0.0, 0.0, 0.0, 0.55)
        header.textAlignment = 1  # NSTextAlignmentCenter
        header.font = UIFont.boldSystemFontOfSize_(16.0)
        header.layer.cornerRadius = 8.0
        header.layer.masksToBounds = True
        root.addSubview_(header)
        self._header = header

        # 底部状态条
        status = UILabel.alloc().initWithFrame_(CGRectMake(12.0, H - 118.0, W - 24.0, 64.0))
        status.text = "正在启动摄像头…"
        status.textColor = ui_white
        status.backgroundColor = UIColor.colorWithRed_green_blue_alpha_(0.0, 0.0, 0.0, 0.55)
        status.textAlignment = 1
        status.numberOfLines = 0
        status.font = UIFont.systemFontOfSize_(14.0)
        status.layer.cornerRadius = 8.0
        status.layer.masksToBounds = True
        root.addSubview_(status)
        self._status = status

        # 人脸标注框 / 中文标签（最多同时显示 4 张脸，复用对象）
        self._cg_green = _resolve(ui_green.CGColor)
        self._cg_yellow = _resolve(ui_yellow.CGColor)

        for _ in range(4):
            box = UIView.alloc().initWithFrame_(CGRectMake(0.0, 0.0, 2.0, 2.0))
            box.userInteractionEnabled = False
            box.hidden = True
            box.backgroundColor = ui_clear
            box.layer.borderWidth = 2.5
            box.layer.borderColor = self._cg_yellow
            box.layer.cornerRadius = 6.0
            root.addSubview_(box)

            label = UILabel.alloc().initWithFrame_(CGRectMake(0.0, 0.0, 2.0, 22.0))
            label.userInteractionEnabled = False
            label.hidden = True
            label.textColor = ui_black
            label.backgroundColor = self._ui_yellow
            label.font = UIFont.boldSystemFontOfSize_(13.0)
            label.textAlignment = 1
            label.layer.cornerRadius = 4.0
            label.layer.masksToBounds = True
            root.addSubview_(label)

            self._box_views.append(box)
            self._box_labels.append(label)

        # 摄像头会话
        session = AVCaptureSession.alloc().init()
        try:
            session.sessionPreset = "AVCaptureSessionPreset1280x720"
        except Exception:
            pass

        device = AVCaptureDevice.defaultDeviceWithMediaType_("vide")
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

        self._configure_rotation()

        # 相机权限
        auth = AVCaptureDevice.authorizationStatusForMediaType_("vide")
        if auth == 3:  # AVAuthorizationStatusAuthorized
            self._start_session()
        elif auth == 0:  # NotDetermined -> 弹系统授权框
            self._status.text = "等待相机授权…"
            self._permission_block = Block(self._on_camera_permission, None, c_bool)
            AVCaptureDevice.requestAccessForMediaType_completionHandler_(
                "vide", self._permission_block
            )
        else:
            self._set_status("相机权限被拒绝：请到 设置 → DSH Hello 打开相机权限")

    def _configure_rotation(self):
        try:
            conn = _resolve(self._preview.connection)
            if conn is not None:
                try:
                    conn.videoRotationAngle = 90.0  # iOS 17+
                except Exception:
                    conn.videoOrientation = 1  # AVCaptureVideoOrientationPortrait
        except Exception:
            pass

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
        else:
            try:
                self._fallback_label.text = text
            except Exception:
                pass

    # ------------------------------------------------------------------
    # 线程调度
    # ------------------------------------------------------------------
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

    # ------------------------------------------------------------------
    # 摄像头帧回调（运行在后台串行队列）
    # ------------------------------------------------------------------
    def _on_video_frame(self, sample_buffer):
        now = time.monotonic()
        if now - self._last_face_time < 0.15:
            return
        self._last_face_time = now

        pool_token = None
        if _HAS_POOL:
            try:
                pool_token = _libobjc.objc_autoreleasePoolPush()
            except Exception:
                pool_token = None
        try:
            self._analyze_frame(sample_buffer, now)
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

    def _analyze_frame(self, sample_buffer, now):
        pixel_buffer = _CoreMedia.CMSampleBufferGetImageBuffer(sample_buffer)
        if not pixel_buffer:
            return
        raw_w = int(_CoreVideo.CVPixelBufferGetWidth(pixel_buffer))
        raw_h = int(_CoreVideo.CVPixelBufferGetHeight(pixel_buffer))
        if raw_w <= 0 or raw_h <= 0:
            return

        face_req = VNDetectFaceRectanglesRequest.alloc().init()
        requests = [face_req]

        cls_req = None
        if now - self._last_cls_time >= 1.5:
            self._last_cls_time = now
            try:
                cls_req = VNClassifyImageRequest.alloc().init()
                requests.append(cls_req)
            except Exception:
                cls_req = None

        # initWithCVPixelBuffer:orientation:options: 的 CVPixelBufferRef 参数是
        # ctypes 指针类型（LP___CVBuffer），需要按方法真实的 argtype 做 cast，
        # 直接传 c_void_p/int 会报 "expected LP___CVBuffer instance"。
        handler_alloc = VNImageRequestHandler.alloc()
        init_bound = handler_alloc.initWithCVPixelBuffer_orientation_options_
        pb_type = init_bound.method.method_argtypes[0]
        pb_ptr = ctypes.cast(c_void_p(pixel_buffer), pb_type)
        handler = init_bound(pb_ptr, 6, None)  # 6 = CGImagePropertyOrientationRight
        handler.performRequests_error_(requests, None)

        # 竖屏校正后的画面尺寸（后置摄像头原始帧为横屏）
        if raw_w >= raw_h:
            up_w, up_h = float(raw_h), float(raw_w)
        else:
            up_w, up_h = float(raw_w), float(raw_h)
        W, H = self._W, self._H
        scale = max(W / up_w, H / up_h)  # AspectFill
        disp_w, disp_h = up_w * scale, up_h * scale
        off_x, off_y = (W - disp_w) / 2.0, (H - disp_h) / 2.0

        faces = []
        results = _resolve(face_req.results)
        if results is not None:
            for obs in results:
                bb = _resolve(obs.boundingBox)
                conf = float(_resolve(obs.confidence))
                bx = float(bb.origin.x)
                by = float(bb.origin.y)
                bw = float(bb.size.width)
                bh = float(bb.size.height)
                x = off_x + bx * disp_w
                y = off_y + (1.0 - by - bh) * disp_h
                w = bw * disp_w
                h = bh * disp_h
                hint, ok = _face_hint(bb, conf)
                faces.append((x, y, w, h, hint, ok))

        obj_text = None
        if cls_req is not None:
            try:
                cres = _resolve(cls_req.results)
                if cres is not None and int(_resolve(cres.count)) > 0:
                    top = cres[0]
                    ident = str(_resolve(top.identifier))
                    conf = float(_resolve(top.confidence))
                    obj_text = f"物体: {_zh_object(ident)} {int(round(conf * 100))}%"
                    self._last_object = obj_text
                else:
                    obj_text = self._last_object
            except Exception:
                obj_text = self._last_object
        else:
            obj_text = self._last_object

        self._pending = {"faces": faces, "object": obj_text}
        self._schedule_ui()

    # ------------------------------------------------------------------
    # 主线程更新 UI
    # ------------------------------------------------------------------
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
            return

        faces = pending.get("faces", [])
        obj_text = pending.get("object")

        # 更新人脸框
        for i, box in enumerate(self._box_views):
            label = self._box_labels[i]
            if i < len(faces) and i < 4:
                x, y, w, h, hint, ok = faces[i]
                box.hidden = False
                box.frame = CGRectMake(x, y, w, h)
                box.layer.borderColor = self._cg_green if ok else self._cg_yellow
                label.hidden = False
                label.text = hint
                label.backgroundColor = self._ui_green if ok else self._ui_yellow
                lw = max(w, 138.0)
                if x + lw > self._W - 4.0:
                    lw = max(w, self._W - 8.0 - x)
                lx = min(max(4.0, x), self._W - lw - 4.0)
                ly = y - 24.0
                if ly < 92.0:
                    ly = y + 3.0
                label.frame = CGRectMake(max(0.0, lx), ly, lw, 22.0)
            else:
                if not box.hidden:
                    box.hidden = True
                if not label.hidden:
                    label.hidden = True

        if faces:
            status = f"检测到 {len(faces)} 张人脸"
        else:
            status = "未检测到人脸 · 请把面部对准镜头"
        if obj_text:
            status += "\n" + obj_text
        if status != self._last_status_text:
            self._last_status_text = status
            self._status.text = status


def main():
    return DSHHello()
