--!nonstrict
-- Lyrica bar widget with Manglish/Hinglish toggle and right-click play/pause.

local DEFAULT_HOST = "127.0.0.1"
local DEFAULT_PORT = 8765
local DEFAULT_BASE_URL = "http://127.0.0.1:8765"

local function trim(value)
    if type(value) ~= "string" then
        return ""
    end
    return string.match(value, "^%s*(.-)%s*$") or ""
end

local function normalizeBackendUrl(rawUrl)
    local trimmed = trim(rawUrl)
    if trimmed == "" then
        return nil
    end
    trimmed = string.gsub(trimmed, "/+$", "")

    local host, portPart = string.match(trimmed, "^http://([^/:]+):(%d+)$")
    if host == nil then
        host = string.match(trimmed, "^http://([^/:]+)$")
        if host == nil then
            return nil
        end
    end

    host = string.lower(host)
    if host ~= "127.0.0.1" and host ~= "localhost" then
        return nil
    end

    local port = DEFAULT_PORT
    if portPart ~= nil then
        port = tonumber(portPart)
        if port == nil or port < 1 or port > 65535 then
            return nil
        end
    end

    return "http://" .. host .. ":" .. tostring(port)
end

local function readEnv(name)
    local ok, value = pcall(function()
        if type(noctalia) == "table" and type(noctalia.getenv) == "function" then
            return noctalia.getenv(name)
        end
        return nil
    end)
    if ok and type(value) == "string" then
        return trim(value)
    end
    return ""
end

local function resolveInitialBaseUrl()
    local shared = normalizeBackendUrl(noctalia.state.get("lyrica_backend_url"))
    if shared ~= nil then
        return shared
    end

    local envUrl = normalizeBackendUrl(readEnv("LYRICA_URL"))
    if envUrl ~= nil then
        return envUrl
    end

    local envHost = readEnv("LYRICA_HOST")
    local envPort = readEnv("LYRICA_PORT")
    if envHost ~= "" or envPort ~= "" then
        local host = envHost ~= "" and string.lower(envHost) or DEFAULT_HOST
        if host ~= "127.0.0.1" and host ~= "localhost" then
            host = DEFAULT_HOST
        end
        local port = envPort ~= "" and tonumber(envPort) or DEFAULT_PORT
        if port ~= nil and port >= 1 and port <= 65535 then
            return "http://" .. host .. ":" .. tostring(math.floor(port))
        end
    end

    local ok, configured = pcall(function()
        if type(noctalia) == "table" and type(noctalia.getConfig) == "function" then
            return noctalia.getConfig("backend_url")
        end
        return nil
    end)
    if ok and type(configured) == "string" then
        local normalized = normalizeBackendUrl(configured)
        if normalized ~= nil then
            return normalized
        end
    end

    return DEFAULT_BASE_URL
end

local baseUrl = resolveInitialBaseUrl()
local currentState = noctalia.state.get("lyrica_state")
local displayMode = "romanized" -- "romanized" | "original" | "title"

local function trackText()
    if type(currentState) ~= "table" then
        return "Lyrica: waiting for playback"
    end

    local track = currentState.track or "Unknown track"
    local artists = currentState.artist

    if type(artists) == "table" and #artists > 0 then
        track = track .. " — " .. table.concat(artists, ", ")
    end

    return track
end

local function hasRomanized()
    if type(currentState) ~= "table" then
        return false
    end
    local rom = currentState.romanized_current_lyric
    return type(rom) == "string" and rom ~= ""
end

local function activeLyric()
    if type(currentState) ~= "table" then
        return nil
    end
    if displayMode == "romanized" and hasRomanized() then
        return currentState.romanized_current_lyric
    end
    local orig = currentState.current_lyric
    if type(orig) == "string" and orig ~= "" then
        return orig
    end
    return nil
end

local function getText()
    if type(currentState) ~= "table" then
        return "Lyrica: waiting..."
    end

    local status = currentState.status
    if status == "waiting_for_extension" then
        return "Lyrica: waiting for playback"
    elseif status == "playback_ended" then
        return "Lyrica: playback ended"
    elseif status == "metadata_unavailable" then
        return "Lyrica: identifying track..."
    end

    if displayMode == "title" then
        return trackText()
    end

    if status == "ad_playing" then
        return trackText() .. " · Ad"
    elseif status == "loading_lyrics" then
        return trackText() .. " · Loading lyrics..."
    elseif status == "instrumental" or currentState.lyric_status == "instrumental" then
        return "♪ Instrumental · " .. trackText()
    end

    local lyric = activeLyric()
    local prefix = currentState.paused and "⏸ " or ""

    if type(lyric) == "string" and lyric ~= "" then
        return prefix .. lyric
    end

    if status == "plain_lyrics_only" then
        return prefix .. trackText() .. " · Unsynced lyrics"
    end

    if status == "lyrics_not_found" then
        return prefix .. trackText() .. " · Lyrics not found"
    end

    if currentState.lyric_status == "before_first_lyric" then
        return prefix .. "♪ " .. trackText()
    end

    return prefix .. trackText() .. " · Waiting for lyrics"
end

local function getTooltip()
    if type(currentState) ~= "table" then
        return "Lyrica: waiting for playback"
    end

    local lines = { trackText() }
    if type(currentState.current_lyric) == "string" and currentState.current_lyric ~= "" then
        table.insert(lines, currentState.current_lyric)
    end
    if hasRomanized() and currentState.romanized_current_lyric ~= currentState.current_lyric then
        table.insert(lines, currentState.romanized_current_lyric)
    end
    table.insert(lines, "Click: switch view | Right-click: play/pause")
    return table.concat(lines, "\n")
end

local function render()
    barWidget.render(
        ui.row({ gap = 6, align = "center" }, {
            ui.label({
                text = getText(),
                maxWidth = 420,
                truncate = true
            })
        })
    )
    if barWidget.setTooltip then
        barWidget.setTooltip(getTooltip())
    end
end

noctalia.state.watch("lyrica_backend_url", function(value)
    local normalized = normalizeBackendUrl(value)
    if normalized ~= nil then
        baseUrl = normalized
    end
end)

noctalia.state.watch("lyrica_state", function(value)
    currentState = value
    render()
end)

function onClick()
    if displayMode == "romanized" then
        if hasRomanized() then
            displayMode = "original"
        else
            displayMode = "title"
        end
    elseif displayMode == "original" then
        displayMode = "title"
    else
        displayMode = "romanized"
    end
    render()
end

function onRightClick()
    local body = noctalia.json.encode({
        action = "play_pause",
        video_id = type(currentState) == "table" and currentState.video_id or nil
    })
    noctalia.http({
        url = baseUrl .. "/control",
        method = "POST",
        headers = {
            "Content-Type: application/json",
            "Cache-Control: no-cache"
        },
        body = body
    }, function() end)
end

render()
