import PhotosUI
import SwiftUI
import UniformTypeIdentifiers

struct GradingDemoView: View {

  private enum ImportRequest {
    case example
    case image(URL)
    case preset(URL)
    case photo(PhotosPickerItem)
  }

  private enum Comparison: String, CaseIterable {
    case original = "Original"
    case applied = "Applied"
    case split = "Split"
  }

  @State private var renderer = PreviewRenderer()
  @State private var source: CGImage?
  @State private var sourceName = "Synthetic color chart"
  @State private var preset: XMPPreset?
  @State private var settings: [PresetRecipe.Setting] = []
  @State private var rendered: CGImage?
  @State private var renderID = UUID()
  @State private var comparison = Comparison.applied
  @State private var amount = 1.0
  @State private var selectedPhoto: PhotosPickerItem?
  @State private var importRequest = ImportRequest.example
  @State private var importID = UUID()
  @State private var showsImporter = false
  @State private var importsPreset = true
  @State private var isImporting = false
  @State private var isRendering = false
  @State private var errorMessage: String?

  var body: some View {
    NavigationStack {
      ScrollView {
        VStack(alignment: .leading, spacing: 24) {
          preview

          importControls

          presetDetails
        }
        .padding()
        .frame(maxWidth: 900)
        .frame(maxWidth: .infinity)
      }
      .background(Color(.systemGroupedBackground))
      .navigationTitle("XMP Lab")
      .toolbar {
        ToolbarItem(placement: .topBarTrailing) {
          Menu {
            Button("Load example", systemImage: "sparkles") {
              startImport(.example)
            }

            Button("Remove XMP", systemImage: "xmark.circle") {
              preset = nil
              settings = []
              rendered = nil
              amount = 1
              renderID = UUID()
            }
            .disabled(preset == nil)
          } label: {
            Image(systemName: "ellipsis.circle")
          }
          .accessibilityLabel("Demo options")
          .disabled(isImporting)
        }
      }
      .fileImporter(
        isPresented: $showsImporter,
        // Some file providers report XMPs as generic data. Validate after selection instead.
        allowedContentTypes: importsPreset ? [.item] : [.jpeg, .png, .heic, .tiff]
      ) { result in
        switch result {
        case .success(let url):
          if importsPreset {
            startImport(.preset(url))
          } else {
            startImport(.image(url))
          }
        case .failure(let error):
          errorMessage = error.localizedDescription
        }
      }
      .onChange(of: selectedPhoto) { _, photo in
        if let photo {
          startImport(.photo(photo))
        }
      }
      .onOpenURL { url in
        startImport(.preset(url))
      }
      .task(id: importID) {
        await load(importRequest)
      }
      .task(id: renderID) {
        await render()
      }
      .alert("Could not complete operation", isPresented: Binding(
        get: { errorMessage != nil },
        set: { if !$0 { errorMessage = nil } }
      )) {
        Button("OK", role: .cancel) {
          errorMessage = nil
        }
      } message: {
        Text(errorMessage ?? "")
      }
    }
  }

  private var preview: some View {
    VStack(spacing: 12) {
      ZStack {
        RoundedRectangle(cornerRadius: 20)
          .fill(.black)

        if let source {
          ZStack {
            Image(decorative: source, scale: 1)
              .resizable()

            if let rendered, comparison != .original {
              Image(decorative: rendered, scale: 1)
                .resizable()
                .opacity(amount)
                .mask(alignment: .leading) {
                  if comparison == .split {
                    HStack(spacing: 0) {
                      Color.white
                      Color.clear
                    }
                  } else {
                    Color.white
                  }
                }
            }

            if comparison == .split, rendered != nil {
              Rectangle()
                .fill(.white.opacity(0.8))
                .frame(width: 1)
            }
          }
          .aspectRatio(CGFloat(source.width) / CGFloat(source.height), contentMode: .fit)
          .padding(12)
          .accessibilityLabel("\(sourceName), \(comparison.rawValue) preview")
        }

        if isImporting || isRendering {
          ProgressView(isImporting ? "Importing…" : "Rendering…")
            .padding()
            .background(.regularMaterial, in: .rect(cornerRadius: 12))
        }
      }
      .aspectRatio(1, contentMode: .fit)

      HStack {
        Text(sourceName)
          .lineLimit(1)
        Spacer()
        if let source {
          Text("\(source.width) × \(source.height)")
            .monospacedDigit()
        }
      }
      .font(.caption)
      .foregroundStyle(.secondary)

      Picker("Comparison", selection: $comparison) {
        ForEach(Comparison.allCases, id: \.self) { mode in
          Text(mode.rawValue).tag(mode)
        }
      }
      .pickerStyle(.segmented)
      .disabled(rendered == nil)

      if comparison == .split, rendered != nil {
        Text("Applied ← │ → Original")
          .font(.caption)
          .foregroundStyle(.secondary)
      }

      HStack {
        Text("Amount")
        Slider(value: $amount, in: 0...1)
          .accessibilityLabel("Preset amount")
        Text(amount, format: .percent.precision(.fractionLength(0)))
          .monospacedDigit()
          .frame(minWidth: 44, alignment: .trailing)
      }
      .font(.subheadline)
      .disabled(rendered == nil || comparison == .original)
    }
  }

  private var importControls: some View {
    VStack(alignment: .leading, spacing: 12) {
      Button {
        importsPreset = true
        showsImporter = true
      } label: {
        Label("Open Lightroom XMP", systemImage: "doc.badge.plus")
          .frame(maxWidth: .infinity)
      }
      .buttonStyle(.borderedProminent)
      .controlSize(.large)

      HStack {
        PhotosPicker(selection: $selectedPhoto, matching: .images, preferredItemEncoding: .compatible) {
          Label("Choose photo", systemImage: "photo")
            .frame(maxWidth: .infinity)
        }

        Button {
          importsPreset = false
          showsImporter = true
        } label: {
          Label("Image file", systemImage: "folder")
            .frame(maxWidth: .infinity)
        }
      }
      .buttonStyle(.bordered)

      Text("RGB previews up to 2048 px. No RAW development or Lightroom installation required.")
        .font(.caption)
        .foregroundStyle(.secondary)
    }
    .disabled(isImporting)
  }

  private var presetDetails: some View {
    VStack(alignment: .leading, spacing: 12) {
      Text(preset?.name ?? "No XMP loaded")
        .font(.title3.bold())
        .textSelection(.enabled)

      Label("Exploratory Brightroom preview", systemImage: "exclamationmark.triangle")
        .font(.subheadline.weight(.semibold))
        .foregroundStyle(.orange)

      Text("Mapped settings use Brightroom’s algorithms, not Adobe’s. White balance, profiles, masks, grain and other unsupported settings are not applied. This is not a Lightroom-matching render.")
        .font(.footnote)
        .foregroundStyle(.secondary)

      if preset != nil {
        Text("\(settings.filter { $0.status == .approximate }.count) mapped · \(settings.filter { $0.status == .notApplied }.count) not applied")
          .font(.subheadline.monospacedDigit())

        DisclosureGroup("Imported settings") {
          VStack(spacing: 0) {
            ForEach(settings) { setting in
              VStack(alignment: .leading, spacing: 4) {
                HStack(alignment: .firstTextBaseline) {
                  Text(setting.id)
                    .font(.caption.monospaced())
                  Spacer(minLength: 8)
                  Text(setting.status.rawValue)
                    .font(.caption2)
                    .foregroundStyle(setting.status == .notApplied ? Color.orange : Color.secondary)
                }

                Text(setting.value)
                  .font(.caption)
                  .foregroundStyle(.secondary)
                  .textSelection(.enabled)
              }
              .frame(maxWidth: .infinity, alignment: .leading)
              .padding(.vertical, 8)

              Divider()
            }
          }
        }
      }
    }
    .padding()
    .background(Color(.secondarySystemGroupedBackground), in: .rect(cornerRadius: 16))
  }

  private func load(_ request: ImportRequest) async {
    isImporting = true
    defer {
      if !Task.isCancelled {
        isImporting = false
      }
    }
    do {
      switch request {
      case .example:
        let image = try await renderer.exampleImage()
        guard let url = Bundle.main.url(forResource: "Example", withExtension: "xmp") else {
          throw XMPPreset.ImportError.invalid("The example XMP is missing.")
        }
        let imported = try await renderer.preset(at: url)
        let importedSettings = await renderer.settings(for: imported)
        try Task.checkCancellation()
        source = image
        sourceName = "Synthetic color chart"
        preset = imported
        settings = importedSettings
      case .preset(let url):
        let imported = try await renderer.preset(at: url)
        let importedSettings = await renderer.settings(for: imported)
        try Task.checkCancellation()
        preset = imported
        settings = importedSettings
      case .image(let url):
        let image = try await renderer.image(at: url)
        try Task.checkCancellation()
        source = image
        sourceName = url.lastPathComponent
      case .photo(let photo):
        guard let data = try await photo.loadTransferable(type: Data.self) else {
          throw XMPPreset.ImportError.invalid("This photo could not be downloaded.")
        }
        let image = try await renderer.image(data: data)
        try Task.checkCancellation()
        source = image
        sourceName = "Selected photo"
      }
      rendered = nil
      amount = 1
      comparison = .applied
      renderID = UUID()
    } catch is CancellationError {
    } catch {
      if !Task.isCancelled {
        errorMessage = error.localizedDescription
      }
    }
  }

  private func startImport(_ request: ImportRequest) {
    importRequest = request
    importID = UUID()
  }

  private func render() async {
    isRendering = false
    guard let source, let preset else {
      return
    }
    isRendering = true
    defer {
      if !Task.isCancelled {
        isRendering = false
      }
    }
    do {
      let output = try await renderer.render(source: source, preset: preset)
      try Task.checkCancellation()
      rendered = output
    } catch is CancellationError {
    } catch {
      if !Task.isCancelled {
        errorMessage = error.localizedDescription
      }
    }
  }

}

#Preview {
  GradingDemoView()
}
