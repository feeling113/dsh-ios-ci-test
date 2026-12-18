import SwiftUI

struct ContentView: View {
    @StateObject private var model = AppModel()

    var body: some View {
        ZStack {
            CameraView(model: model)
                .ignoresSafeArea()

            VStack(spacing: 8) {
                HStack(spacing: 8) {
                    Text(model.headerText)
                        .font(.system(size: 15, weight: .bold))
                        .foregroundColor(.white)
                        .lineLimit(1)
                        .minimumScaleFactor(0.7)
                        .padding(.horizontal, 12)
                        .frame(height: 36)
                        .frame(maxWidth: .infinity, alignment: .center)
                        .background(Color.black.opacity(0.55))
                        .cornerRadius(8)

                    Button(action: { model.controller?.switchCamera() }) {
                        Text("切换镜头")
                            .font(.system(size: 14, weight: .bold))
                            .foregroundColor(.white)
                            .frame(width: 96, height: 36)
                            .background(Color.black.opacity(0.55))
                            .cornerRadius(8)
                    }
                }

                if model.mode == .frontAR {
                    HStack {
                        Spacer()
                        Button(action: { model.controller?.toggleMesh() }) {
                            Text(model.showMesh ? "网格: 开" : "网格: 关")
                                .font(.system(size: 14, weight: .bold))
                                .foregroundColor(.white)
                                .frame(width: 96, height: 36)
                                .background(Color.black.opacity(0.55))
                                .cornerRadius(8)
                        }
                    }
                }

                Spacer()

                if let status = model.statusText {
                    Text(status)
                        .font(.system(size: 14, weight: .bold))
                        .foregroundColor(.white)
                        .multilineTextAlignment(.center)
                        .lineLimit(2)
                        .padding(.horizontal, 12)
                        .padding(.vertical, 8)
                        .frame(maxWidth: .infinity)
                        .background(Color.black.opacity(0.55))
                        .cornerRadius(8)
                        .padding(.bottom, 8)
                }
            }
            .padding(.horizontal, 12)
            .padding(.top, 4)
        }
        .background(Color.black.ignoresSafeArea())
    }
}
