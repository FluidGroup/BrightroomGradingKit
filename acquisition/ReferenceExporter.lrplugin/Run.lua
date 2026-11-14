local LrApplication = import "LrApplication"
local LrDialogs = import "LrDialogs"
local LrDigest = import "LrDigest"
local LrExportSession = import "LrExportSession"
local LrFileUtils = import "LrFileUtils"
local LrPathUtils = import "LrPathUtils"
local LrTasks = import "LrTasks"

LrTasks.startAsyncTask(function()
  local job = dofile(LrPathUtils.child(_PLUGIN.path, "Job.lua"))
  local log
  local function record(message)
    log:write(message .. "\n")
    log:flush()
  end
  local ok, message = LrTasks.pcall(function()
    local catalog = LrApplication.activeCatalog()
    assert(catalog:getPath() == job.catalog, "Open the catalog named in the prepared job")
    assert(not LrFileUtils.exists(job.output), "Output exists; preserve previous evidence and prepare a fresh run")
    assert(#job.cases > 0 and #job.cases <= 2000, "Invalid acquisition size")
    for _, case in ipairs(job.cases) do
      assert(LrPathUtils.parent(case.input) == job.inputs, "Unexpected input directory")
      local input = assert(io.open(case.input, "rb"))
      local hash = LrDigest.SHA256.init()
      while true do
        local bytes = input:read(1024 * 1024)
        if not bytes then break end
        hash:update(bytes)
      end
      input:close()
      assert(hash:digest() == case.sha256, "Prepared input changed: " .. case.id)
    end
    LrFileUtils.createAllDirectories(job.output)
    log = assert(io.open(LrPathUtils.child(job.output, "acquisition.log"), "w"))
    record("catalog\t" .. catalog:getPath())
    record("requested\t" .. #job.cases)
    local count = 0
    local imported = {}
    local function export(photos, output)
      local session = LrExportSession {
        photosToExport = photos,
        exportSettings = {
          LR_exportServiceProvider = "com.adobe.ag.export.file",
          LR_export_destinationType = "specificFolder",
          LR_export_destinationPathPrefix = output,
          LR_export_useSubfolder = false,
          LR_collisionHandling = "skip",
          LR_format = "TIFF",
          LR_export_bitDepth = 16,
          LR_export_colorSpace = "ProPhotoRGB",
          LR_tiff_compressionMethod = "compressionMethod_None",
          LR_tiff_preserveTransparency = false,
          LR_size_doConstrain = false,
          LR_outputSharpeningOn = false,
          LR_useWatermark = false,
          LR_enableHDRDisplay = false,
          LR_renamingTokensOn = false,
          LR_extensionCase = "lowercase",
          LR_minimizeEmbeddedMetadata = false,
          LR_metadata_keywordOptions = "flat",
          LR_reimportExportedPhoto = false,
          LR_export_postProcessing = "doNothing",
        },
      }
      for _, rendition in session:renditions() do
        local rendered, path = rendition:waitForRender()
        assert(rendered and not rendition.wasSkipped, tostring(path))
        assert(LrPathUtils.parent(path) == output, "Unexpected output destination")
        assert(LrFileUtils.exists(path), "Rendition is missing")
        count = count + 1
        record("exported\t" .. path)
      end
    end
    for start = 1, #job.cases, 200 do
      local photos = {}
      for index = start, math.min(start + 199, #job.cases) do
        local case = job.cases[index]
        if not case.reuseID then
          local photo = catalog:findPhotoByPath(case.input)
          assert(not photo, "Input was already imported; use a fresh run rather than stale catalog settings")
          catalog:withWriteAccessDo("Add synthetic Brightroom reference", function()
            photo = catalog:addPhoto(case.input)
          end, { timeout = 30 })
          assert(photo, "Could not add input: " .. case.id)
          photos[#photos + 1] = photo
          imported[case.id] = photo
          record("added\t" .. case.id)
        end
      end
      if #photos > 0 then export(photos, job.output) end
    end
    for _, case in ipairs(job.cases) do
      if case.reuseID then
        local photo = assert(imported[case.reuseID], "Repeat source missing")
        local directory = LrPathUtils.child(job.output, case.id)
        LrFileUtils.createAllDirectories(directory)
        export({photo}, directory)
        record("repeat\t" .. case.id .. "\t" .. case.reuseID)
      end
    end
    assert(count == #job.cases, "Incomplete acquisition")
    record("complete\t" .. count)
  end)
  if not ok and log then record("failed\t" .. tostring(message)) end
  if log then log:close() end
  LrDialogs.message("Brightroom references", ok and "Acquisition complete. Run acquire.py register to audit the exports." or tostring(message), ok and "info" or "critical")
end)
