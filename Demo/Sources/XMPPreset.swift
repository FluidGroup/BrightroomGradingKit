import Foundation

/// The top-level Camera Raw settings in a preset or photo sidecar, not local-mask settings.
struct XMPPreset: Sendable {

  let name: String
  let settings: [String: [String]]

  init(data: Data, fallbackName: String) throws {
    guard data.count <= 4 * 1_024 * 1_024 else {
      throw ImportError.invalid("XMP files must be smaller than 4 MB.")
    }

    let reader = Reader()
    let parser = XMLParser(data: data)
    parser.shouldProcessNamespaces = true
    parser.shouldReportNamespacePrefixes = true
    parser.shouldResolveExternalEntities = false
    parser.externalEntityResolvingPolicy = .never
    parser.delegate = reader
    guard parser.parse(), reader.failure == nil else {
      throw ImportError.invalid(reader.failure ?? "This file is not valid XMP XML.")
    }
    guard !reader.settings.isEmpty else {
      throw ImportError.invalid("No top-level Adobe Camera Raw settings were found.")
    }

    self.settings = reader.settings
    if let name = reader.settings["Name"]?.first, !name.isEmpty {
      self.name = name
    } else {
      self.name = fallbackName
    }
  }

  enum ImportError: LocalizedError {

    case invalid(String)

    var errorDescription: String? {
      switch self {
      case .invalid(let message):
        message
      }
    }

  }

  private final class Reader: NSObject, XMLParserDelegate {

    private static let cameraRaw = "http://ns.adobe.com/camera-raw-settings/1.0/"
    private static let rdf = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"

    private struct Element {

      let name: String
      let namespace: String?
      let attributes: [String: String]
      var text = ""
      var children: [Element] = []

      var values: [String] {
        guard !children.isEmpty else {
          return [text.trimmingCharacters(in: .whitespacesAndNewlines)]
        }
        if children.count == 1,
          let container = children.first,
          container.namespace == Reader.rdf,
          ["Seq", "Bag", "Alt"].contains(container.name),
          container.children.allSatisfy({
            $0.namespace == Reader.rdf && $0.name == "li" && $0.children.isEmpty
          })
        {
          let items = container.children
          if container.name == "Alt",
            let preferred = items.first(where: { $0.attributes["xml:lang"] == "x-default" })
          {
            return preferred.values
          }
          return items.flatMap(\.values)
        }
        return ["[nested structure — not applied]"]
      }

    }

    var settings: [String: [String]] = [:]
    var failure: String?
    private var stack: [Element] = []
    private var namespaces: [String: [String]] = [:]
    private var elementCount = 0

    func parser(_ parser: XMLParser, didStartMappingPrefix prefix: String, toURI namespaceURI: String) {
      namespaces[prefix, default: []].append(namespaceURI)
    }

    func parser(_ parser: XMLParser, didEndMappingPrefix prefix: String) {
      namespaces[prefix]?.removeLast()
    }

    func parser(
      _ parser: XMLParser,
      didStartElement elementName: String,
      namespaceURI: String?,
      qualifiedName qName: String?,
      attributes attributeDict: [String: String]
    ) {
      elementCount += 1
      guard stack.count < 64, elementCount <= 20_000 else {
        failure = "This XMP structure is too complex."
        parser.abortParsing()
        return
      }
      if namespaceURI == Self.rdf, elementName == "Description",
        stack.last?.namespace == Self.rdf, stack.last?.name == "RDF"
      {
        for (key, value) in attributeDict {
          let parts = key.split(separator: ":", maxSplits: 1)
          if parts.count == 2, namespaces[String(parts[0])]?.last == Self.cameraRaw {
            record(String(parts[1]), values: [value], parser: parser)
          }
        }
      }
      stack.append(.init(name: elementName, namespace: namespaceURI, attributes: attributeDict))
    }

    func parser(_ parser: XMLParser, foundCharacters string: String) {
      guard !stack.isEmpty else {
        return
      }
      stack[stack.count - 1].text += string
    }

    func parser(_ parser: XMLParser, foundCDATA CDATABlock: Data) {
      self.parser(parser, foundCharacters: String(decoding: CDATABlock, as: UTF8.self))
    }

    func parser(
      _ parser: XMLParser,
      didEndElement elementName: String,
      namespaceURI: String?,
      qualifiedName qName: String?
    ) {
      guard let element = stack.popLast() else {
        return
      }
      if element.namespace == Self.cameraRaw,
        stack.last?.namespace == Self.rdf, stack.last?.name == "Description",
        stack.dropLast().last?.namespace == Self.rdf, stack.dropLast().last?.name == "RDF"
      {
        record(element.name, values: element.values, parser: parser)
      }
      if !stack.isEmpty {
        stack[stack.count - 1].children.append(element)
      }
    }

    func parser(_ parser: XMLParser, foundInternalEntityDeclarationWithName name: String, value: String?) {
      failure = "XMP entity declarations are not supported."
      parser.abortParsing()
    }

    private func record(_ name: String, values: [String], parser: XMLParser) {
      if let previous = settings[name], previous != values {
        failure = "Conflicting values for \(name)."
        parser.abortParsing()
        return
      }
      settings[name] = values
    }

  }

}
