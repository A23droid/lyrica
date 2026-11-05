
--!nonstrict
-- Lyrica service with diagnostic state reporting.

local ENDPOINT = "http://127.0.0.1:8765/lyrics-state"
local UPDATE_INTERVAL = 100

local requestInFlight = false

noctalia.setUpdateInterval(UPDATE_INTERVAL)

function update()
    if requestInFlight then
        return
    end

    requestInFlight = true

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
            noctalia.state.set("lyrica_debug", "HTTP: no response")
            return
        end

        if not response.ok then
            noctalia.state.set(
                "lyrica_debug",
                "HTTP error: " .. tostring(response.status)
            )
            return
        end

        local ok, decoded = pcall(
            noctalia.json.decode,
            response.body or ""
        )

        if not ok then
            noctalia.state.set("lyrica_debug", "JSON decode failed")
            return
        end

        if type(decoded) ~= "table" or type(decoded.state) ~= "table" then
            noctalia.state.set("lyrica_debug", "Missing decoded.state")
            return
        end

        local data = decoded.state

        noctalia.state.set("lyrica_state", data)

        noctalia.state.set(
            "lyrica_debug",
            "Received: " ..
            tostring(data.status) ..
            " | " ..
            tostring(data.current_lyric)
        )
    end)
end