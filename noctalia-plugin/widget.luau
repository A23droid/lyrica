
--!nonstrict
-- Lyrica bar widget.

local currentState = noctalia.state.get("lyrica_state")
local displayMode = "lyric"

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

local function getText()
    if type(currentState) ~= "table" then
        return "Lyrica: waiting..."
    end

    if displayMode == "title" then
        return trackText()
    end

    local lyric = currentState.current_lyric

    if type(lyric) == "string" and lyric ~= "" then
        return lyric
    end

    if currentState.status == "plain_lyrics_only" then
        return trackText() .. " · Unsynced lyrics"
    end

    if currentState.status == "lyrics_not_found" then
        return trackText() .. " · Lyrics not found"
    end

    return trackText() .. " · Waiting for lyrics"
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
end

noctalia.state.watch("lyrica_state", function(value)
    currentState = value
    render()
end)

function onClick()
    displayMode = displayMode == "title" and "lyric" or "title"
    render()
end

render()
