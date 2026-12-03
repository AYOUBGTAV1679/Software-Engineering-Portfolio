-- Bounded FIFO for decoded video frames.
-- This module deliberately does not call ImGui: texture creation/release must
-- stay on MoonLoader's main thread unless the active wrapper proves otherwise.
local Cache = {}
Cache.__index = Cache

function Cache.new(capacity)
	capacity = tonumber(capacity) or 3
	capacity = math.floor(capacity)
	if capacity < 2 then capacity = 2 end
	if capacity > 8 then capacity = 8 end
	return setmetatable({
		capacity = capacity,
		items = {},
		head = 1,
		tail = 1,
		count = 0,
		dropped = 0
	}, Cache)
end

function Cache:size()
	return self.count
end

function Cache:isFull()
	return self.count >= self.capacity
end

function Cache:isEmpty()
	return self.count == 0
end

function Cache:push(frame)
	if type(frame) ~= "table" or (type(frame.path) ~= "string" and frame.texture == nil) then
		return false, "invalid frame"
	end
	if self:isFull() then
		return false, "cache full"
	end
	self.items[self.tail] = frame
	self.tail = (self.tail % self.capacity) + 1
	self.count = self.count + 1
	return true
end

function Cache:pop()
	if self:isEmpty() then return nil end
	local frame = self.items[self.head]
	self.items[self.head] = nil
	self.head = (self.head % self.capacity) + 1
	self.count = self.count - 1
	return frame
end

function Cache:clear(release)
	while not self:isEmpty() do
		local frame = self:pop()
		if release and frame and frame.texture then
			pcall(release, frame.texture)
		end
	end
	self.items = {}
	self.head, self.tail, self.count = 1, 1, 0
end

return Cache
