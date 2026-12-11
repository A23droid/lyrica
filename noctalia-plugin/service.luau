--!nonstrict
-- Lyrica service with stale-state recovery, configurable backend URL, and diagnostic reporting.

local DEFAULT_HOST = "127.0.0.1"
local DEFAULT_PORT = 8765
local DEFAULT_BASE_URL = "http://127.0.0.1:8765"
local UPDATE_INTERVAL = 100
local REQUEST_TIMEOUT_SEC = 3
local MAX_FAILURES_BEFORE_CLEAR = 5

local function trim(value)
    if type(value) ~= "string" then
        return ""
    end
    return string.match(value, "^%s*(.-)%s*$") or ""
end

local function parsePort(rawPort)
    local text = trim(tostring(rawPort or ""))
    if not string.match(text, "^%d+$") then
        return nil
    end
    local port = tonumber(text)
    if port == nil or port < 1 or port > 65535 then
        return nil
    end
    return port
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
        port = parsePort(portPart)
        if port == nil then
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

local function resolveEnvBaseUrl()
    local envUrl = readEnv("LYRICA_URL")
    if envUrl ~= "" then
        local normalized = normalizeBackendUrl(envUrl)
        if normalized ~= nil then
            return normalized
        end
    end

    local envHost = readEnv("LYRICA_HOST")
    local envPort = readEnv("LYRICA_PORT")
    if envHost ~= "" or envPort ~= "" then
        local host = envHost ~= "" and string.lower(envHost) or DEFAULT_HOST
        if host ~= "127.0.0.1" and host ~= "localhost" then
            host = DEFAULT_HOST
        end
        local port = envPort ~= "" and parsePort(envPort) or DEFAULT_PORT
        if port ~= nil then
            return "http://" .. host .. ":" .. tostring(port)
        end
    end

    return nil
end

local envBaseUrl = resolveEnvBaseUrl()

local function resolveBaseUrl()
    if envBaseUrl ~= nil then
        return envBaseUrl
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

local baseUrl = resolveBaseUrl()
noctalia.state.set("lyrica_backend_url", baseUrl)

local requestInFlight = false
local requestStartedAt = 0
local consecutiveFailures = 0
local lastEncodedState = nil

noctalia.setUpdateInterval(UPDATE_INTERVAL)

local function clearState(reason)
    if lastEncodedState ~= nil then
        lastEncodedState = nil
        noctalia.state.set("lyrica_state", nil)
    end
    noctalia.state.set("lyrica_debug", reason)
end

local function publishState(data)
    if type(data) ~= "table" then
        clearState("Waiting for Lyrica backend")
        return
    end

    local encoded = noctalia.json.encode(data)
    if encoded ~= lastEncodedState then
        lastEncodedState = encoded
        noctalia.state.set("lyrica_state", data)
    end

    noctalia.state.set(
        "lyrica_debug",
        "Received: " ..
        tostring(data.status) ..
        " | " ..
        tostring(data.current_lyric)
    )
end

function update()
    local nextBaseUrl = resolveBaseUrl()
    if nextBaseUrl ~= baseUrl then
        baseUrl = nextBaseUrl
        consecutiveFailures = 0
        noctalia.state.set("lyrica_backend_url", baseUrl)
    end

    local now = os.clock()
    if requestInFlight then
        if now - requestStartedAt < REQUEST_TIMEOUT_SEC then
            return
        end
        requestInFlight = false
    end

    requestInFlight = true
    requestStartedAt = now
    local activeBaseUrl = baseUrl

    noctalia.http({
        url = activeBaseUrl .. "/lyrics-state",
        method = "GET",
        headers = {
            "Accept: application/json",
            "Cache-Control: no-cache"
        }
    }, function(response)
        requestInFlight = false

        if response == nil then
            consecutiveFailures = consecutiveFailures + 1
            local msg = "HTTP: no response (" .. activeBaseUrl .. ")"
            if consecutiveFailures >= MAX_FAILURES_BEFORE_CLEAR then
                clearState(msg)
            else
                noctalia.state.set("lyrica_debug", msg)
            end
            return
        end

        if not response.ok then
            consecutiveFailures = consecutiveFailures + 1
            local msg = "HTTP error: " .. tostring(response.status) .. " (" .. activeBaseUrl .. ")"
            if consecutiveFailures >= MAX_FAILURES_BEFORE_CLEAR then
                clearState(msg)
            else
                noctalia.state.set("lyrica_debug", msg)
            end
            return
        end

        local ok, decoded = pcall(
            noctalia.json.decode,
            response.body or ""
        )

        if not ok or type(decoded) ~= "table" then
            consecutiveFailures = consecutiveFailures + 1
            noctalia.state.set("lyrica_debug", "JSON decode failed")
            return
        end

        consecutiveFailures = 0
        publishState(decoded.state)
    end)
end

function onClose()
    requestInFlight = false
end
