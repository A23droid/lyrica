--!nonstrict
-- Lyrica bar widget with Manglish/Hinglish toggle and right-click play/pause.

local CONTROL_ENDPOINT = "http://127.0.0.1:8765/control"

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
        url = CONTROL_ENDPOINT,
        method = "POST",
        headers = {
            "Content-Type: application/json",
            "Cache-Control: no-cache"
        },
        body = body
    }, function() end)
end

render()
