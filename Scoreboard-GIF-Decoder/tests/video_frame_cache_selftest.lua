local Cache = require 'video_frame_cache'

local cache = Cache.new(3)
assert(cache:size() == 0 and cache:isEmpty())
assert(not cache:push({pts = 0.0}))
assert(Cache.new(1).capacity == 2)
assert(Cache.new(99).capacity == 8)
assert(cache:push({path = "a.bmp", pts = 0.0, delay = 0.033}))
assert(cache:push({path = "b.bmp", pts = 0.033, delay = 0.033}))
assert(cache:push({path = "c.bmp", pts = 0.066, delay = 0.033}))
assert(cache:isFull())
local ok, err = cache:push({path = "d.bmp"})
assert(not ok and err == "cache full")
assert(cache:pop().path == "a.bmp")
assert(cache:push({path = "d.bmp"}))
assert(cache:pop().path == "b.bmp")
assert(cache:pop().path == "c.bmp")
assert(cache:pop().path == "d.bmp")
assert(cache:isEmpty())

local released = 0
cache:push({texture = "texture-e", pts = 0.1, delay = 0.033})
cache:clear(function(texture)
	assert(texture == "texture-e")
	released = released + 1
end)
assert(released == 1 and cache:size() == 0)
print("video_frame_cache_selftest: all checks passed")
