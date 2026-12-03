-- Selects the next video-frame interval from presentation timestamps.
-- Native video remains experimental; this module is pure Lua and independently testable.
local M = {}

local FALLBACK_DELAY = 1 / 30
local MAX_PTS_DELTA = 5

local function isFiniteNumber(value)
	return type(value) == "number"
		and value == value
		and value ~= math.huge
		and value ~= -math.huge
end

function M.next_delay(previousPts, currentPts)
	local validCurrent = isFiniteNumber(currentPts)
	if validCurrent and isFiniteNumber(previousPts) then
		local delta = currentPts - previousPts
		if delta > 0 and delta <= MAX_PTS_DELTA then
			return delta, true
		end
	end
	return FALLBACK_DELAY, validCurrent
end

-- Advance against an absolute playback clock so decoding/upload cost does not
-- get added to every frame interval. If the renderer falls far behind, resync
-- instead of trying to decode a backlog of stale frames.
function M.next_due(previousDue, now, delay)
	if not isFiniteNumber(now) or not isFiniteNumber(delay) or delay <= 0 then
		return now + FALLBACK_DELAY
	end
	local due = isFiniteNumber(previousDue) and previousDue > 0
		and (previousDue + delay) or (now + delay)
	if due < now - math.max(delay * 2, 0.1) then
		return now + delay
	end
	return due
end

return M
