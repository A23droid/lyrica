--!nonstrict
-- Lyrica karaoke panel: previous, current, next, and Manglish/Hinglish romanization.

local currentState = noctalia.state.get("lyrica_state")

noctalia.state.watch("lyrica_state", function(value)
    currentState = value
end)

local function lyricText(key, fallback)
    if type(currentState) ~= "table" then
        return fallback
    end

    local value = currentState[key]
    if type(value) == "string" and value ~= "" then
        return value
    end
    return fallback
end

local function plainPreview(text)
    if type(text) ~= "string" or text == "" then
        return "Unsynchronized lyrics unavailable."
    end
    local preview = {}
    local count = 0
    for line in string.gmatch(text, "[^\r\n]+") do
        count = count + 1
        table.insert(preview, line)
        if count >= 10 then
            break
        end
    end
    return table.concat(preview, "\n")
end

panel.render(function()
    local track = "Unknown track"
    local artist = ""
    local status = "waiting"
    local script = "latin"

    if type(currentState) == "table" then
        track = currentState.track or track
        status = currentState.status or status
        script = currentState.script or script
        if type(currentState.artist) == "table" then
            artist = table.concat(currentState.artist, ", ")
        end
    end

    local statusLine = "Status: " .. status
    if type(currentState) == "table" and currentState.paused then
        statusLine = statusLine .. " (paused)"
    end
    if script ~= "latin" then
        statusLine = statusLine .. " · " .. script
    end

    local prevLine = lyricText("previous_lyric", " ")
    local currLine = lyricText("current_lyric", "Waiting for synchronized lyrics...")
    local nextLine = lyricText("next_lyric", " ")
    local romLine = lyricText("romanized_current_lyric", "")

    if status == "waiting_for_extension" then
        track = "Waiting for browser playback"
        currLine = "Open YouTube or YouTube Music to begin."
    elseif status == "instrumental" or (type(currentState) == "table" and currentState.lyric_status == "instrumental") then
        currLine = "♪ Instrumental"
        romLine = ""
    elseif status == "plain_lyrics_only" then
        local body = lyricText("romanized_lyrics", "")
        if body == "" then
            body = lyricText("lyrics", "")
        end
        prevLine = "Unsynchronized lyrics"
        currLine = plainPreview(body)
        nextLine = " "
        romLine = ""
    elseif status == "lyrics_not_found" then
        currLine = "No lyrics found on LRCLIB."
        romLine = ""
    elseif status == "loading_lyrics" then
        currLine = "Searching lyrics..."
        romLine = ""
    end

    local children = {
        ui.label({ text = "LYRICA", fontSize = 12 }),
        ui.label({ text = track, fontSize = 20 }),
        ui.label({ text = artist, fontSize = 13 }),
        ui.label({ text = prevLine, fontSize = 15 }),
        ui.label({ text = currLine, fontSize = status == "plain_lyrics_only" and 14 or 24 }),
    }

    if romLine ~= "" and romLine ~= currLine then
        table.insert(children, ui.label({ text = romLine, fontSize = 18 }))
    end

    table.insert(children, ui.label({ text = nextLine, fontSize = 15 }))
    table.insert(children, ui.label({ text = statusLine, fontSize = 11 }))

    return ui.column({
        spacing = 12,
        children = children
    })
end)
