--!nonstrict
-- Lyrica service with stale-state recovery and diagnostic reporting.

local ENDPOINT = "http://127.0.0.1:8765/lyrics-state"
local UPDATE_INTERVAL = 100
local REQUEST_TIMEOUT_SEC = 3
local MAX_FAILURES_BEFORE_CLEAR = 5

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
    local now = os.clock()
    if requestInFlight then
        if now - requestStartedAt < REQUEST_TIMEOUT_SEC then
            return
        end
        requestInFlight = false
    end

    requestInFlight = true
    requestStartedAt = now

    noctalia.http({
        url = ENDPOINT,
        method = "GET",
        headers = {
            "Accept: application/json",
            "Cache-Control: no-cache"
        }
    }, function(response)
        requestInFlight = false

        if response == nil then
            consecutiveFailures = consecutiveFailures + 1
            if consecutiveFailures >= MAX_FAILURES_BEFORE_CLEAR then
                clearState("HTTP: no response")
            else
                noctalia.state.set("lyrica_debug", "HTTP: no response")
            end
            return
        end

        if not response.ok then
            consecutiveFailures = consecutiveFailures + 1
            local msg = "HTTP error: " .. tostring(response.status)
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
