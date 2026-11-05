--!nonstrict
-- Lyrica karaoke panel: previous, current and next timed lyric.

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

panel.render(function()
    local track = "Unknown track"
    local artist = ""

    if type(currentState) == "table" then
        track = currentState.track or track
        if type(currentState.artist) == "table" then
            artist = table.concat(currentState.artist, ", ")
        end
    end

    local status = type(currentState) == "table"
        and (currentState.status or "waiting")
        or "waiting"

    return ui.column({
        spacing = 16,
        children = {
            ui.label({ text = "LYRICA", fontSize = 12 }),
            ui.label({ text = track, fontSize = 20 }),
            ui.label({ text = artist, fontSize = 13 }),
            ui.label({
                text = lyricText("previous_lyric", " "),
                fontSize = 16
            }),
            ui.label({
                text = lyricText("current_lyric", "Waiting for synchronized lyrics..."),
                fontSize = 25
            }),
            ui.label({
                text = lyricText("next_lyric", " "),
                fontSize = 16
            }),
            ui.label({ text = "Status: " .. status, fontSize = 11 })
        }
    })
end)
