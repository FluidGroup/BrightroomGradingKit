#if canImport(UIKit)
import BrightroomEngine
import BrightroomGradingKit
import BrightroomParametric
import BrightroomUI
import SwiftUI

/// The same binding and adjustment UI, with one host-owned render choice.
public struct GradingEditor: View {

  @Binding private var document: ImageEditorDocument
  @State private var usesGrading = false
  private let grading: AdjustmentRendering
  private let onExport: (Result<RenderedImage, any Error>) -> Void

  public init(
    document: Binding<ImageEditorDocument>,
    onExport: @escaping (Result<RenderedImage, any Error>) -> Void
  ) {
    var setup = AdjustmentRendering.Setup()
    GradingImplementation().install(into: &setup)
    self.grading = setup.makeRendering()
    self._document = document
    self.onExport = onExport
  }

  public var body: some View {
    let rendering: AdjustmentRendering = usesGrading
      ? grading : .standard
    VStack {
      Toggle("Experimental GradingKit", isOn: $usesGrading)
      ImageEditor(document: $document, onDone: {
        let snapshot = document
        Task {
          do {
            onExport(.success(try await snapshot.render(adjustmentRendering: rendering)))
          } catch {
            onExport(.failure(error))
          }
        }
      })
      .adjustmentRendering(rendering)
    }
  }
}
#endif
