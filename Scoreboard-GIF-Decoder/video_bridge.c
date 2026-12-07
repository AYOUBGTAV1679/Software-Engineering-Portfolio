/*
 * video_bridge.c
 *
 * A thin C wrapper around FFmpeg's libavformat/libavcodec/swscale,
 * exposing an opaque handle and a flat LuaJIT FFI API.
 *
 * STATUS:
 * The source is syntax-checked by CI against the Ubuntu FFmpeg development
 * headers. It has NOT been built as a Windows DLL or tested in the target
 * MoonLoader/ImGui runtime. Video playback must remain experimental.
 *
 * BUILD (Windows, MinGW-w64 + a matching shared FFmpeg development package):
 *
 *   gcc -shared -O2 -o video_bridge.dll video_bridge.c ^
 *       -Ipath\to\ffmpeg\include -Lpath\to\ffmpeg\lib ^
 *       -lavformat -lavcodec -lavutil -lswscale
 *
 * Ship the FFmpeg runtime DLLs from the same build beside video_bridge.dll
 * and the host executable. ABI and DLL compatibility still need validation.
 */

#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#endif

#include <libavformat/avformat.h>
#include <libavcodec/avcodec.h>
#include <libavutil/error.h>
#include <libavutil/imgutils.h>
#include <libavutil/mem.h>
#include <libswscale/swscale.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif

#define VIDEO_MAX_PIXELS 4000000LL

typedef struct {
    AVFormatContext *fmt_ctx;
    AVCodecContext  *codec_ctx;
    struct SwsContext *sws_ctx;
    AVFrame *frame;
    AVFrame *rgba_frame;
    AVPacket *packet;
    int video_stream_index;
    double duration_seconds;
    int last_error;
    int width;              /* output dimensions sent to Lua/ImGui */
    int height;
    int source_width;       /* coded dimensions from the input stream */
    int source_height;
    uint8_t *rgba_buffer;
    int rgba_buffer_size;
    int input_eof;
    int flush_sent;
} VideoHandle;

static void video_release(VideoHandle *v) {
    if (!v) return;

    if (v->rgba_buffer) av_free(v->rgba_buffer);
    if (v->packet) av_packet_free(&v->packet);
    if (v->frame) av_frame_free(&v->frame);
    if (v->rgba_frame) av_frame_free(&v->rgba_frame);
    if (v->sws_ctx) sws_freeContext(v->sws_ctx);
    if (v->codec_ctx) avcodec_free_context(&v->codec_ctx);
    if (v->fmt_ctx) avformat_close_input(&v->fmt_ctx);
    free(v);
}

API void *video_open(const char *path) {
    if (!path || !path[0]) return NULL;

    VideoHandle *v = (VideoHandle *)calloc(1, sizeof(VideoHandle));
    if (!v) return NULL;
    v->video_stream_index = -1;

    if (avformat_open_input(&v->fmt_ctx, path, NULL, NULL) != 0) {
        video_release(v);
        return NULL;
    }

    if (avformat_find_stream_info(v->fmt_ctx, NULL) < 0) {
        video_release(v);
        return NULL;
    }

    for (unsigned int i = 0; i < v->fmt_ctx->nb_streams; i++) {
        if (v->fmt_ctx->streams[i]->codecpar->codec_type == AVMEDIA_TYPE_VIDEO) {
            v->video_stream_index = (int)i;
            break;
        }
    }
    if (v->video_stream_index < 0) {
        video_release(v);
        return NULL;
    }

    AVStream *video_stream = v->fmt_ctx->streams[v->video_stream_index];
    if (video_stream->duration != AV_NOPTS_VALUE && video_stream->duration > 0) {
        v->duration_seconds = (double)video_stream->duration * av_q2d(video_stream->time_base);
    } else if (v->fmt_ctx->duration != AV_NOPTS_VALUE && v->fmt_ctx->duration > 0) {
        v->duration_seconds = (double)v->fmt_ctx->duration / (double)AV_TIME_BASE;
    }

    AVCodecParameters *codecpar =
        v->fmt_ctx->streams[v->video_stream_index]->codecpar;
    const AVCodec *codec = avcodec_find_decoder(codecpar->codec_id);
    if (!codec) {
        video_release(v);
        return NULL;
    }

    v->codec_ctx = avcodec_alloc_context3(codec);
    if (!v->codec_ctx
        || avcodec_parameters_to_context(v->codec_ctx, codecpar) < 0
        || avcodec_open2(v->codec_ctx, codec, NULL) < 0) {
        video_release(v);
        return NULL;
    }

    v->source_width = v->codec_ctx->width;
    v->source_height = v->codec_ctx->height;
    if (v->source_width <= 0 || v->source_height <= 0
        || (int64_t)v->source_width * (int64_t)v->source_height > VIDEO_MAX_PIXELS) {
        video_release(v);
        return NULL;
    }

    /* Preserve the video's native pixel dimensions.
       Performance must come from decode-ahead/cache scheduling, not by
       silently reducing the source resolution. */
    v->width = v->source_width;
    v->height = v->source_height;

    v->frame = av_frame_alloc();
    v->rgba_frame = av_frame_alloc();
    v->packet = av_packet_alloc();
    if (!v->frame || !v->rgba_frame || !v->packet) {
        video_release(v);
        return NULL;
    }

    v->rgba_buffer_size = av_image_get_buffer_size(
        AV_PIX_FMT_BGRA, v->width, v->height, 1
    );
    if (v->rgba_buffer_size <= 0) {
        video_release(v);
        return NULL;
    }

    v->rgba_buffer = (uint8_t *)av_malloc((size_t)v->rgba_buffer_size);
    if (!v->rgba_buffer) {
        video_release(v);
        return NULL;
    }

    if (av_image_fill_arrays(
            v->rgba_frame->data,
            v->rgba_frame->linesize,
            v->rgba_buffer,
            AV_PIX_FMT_BGRA,
            v->width,
            v->height,
            1) < 0) {
        video_release(v);
        return NULL;
    }

    return v;
}

/* Read the source duration without starting the asynchronous frame decoder.
 * This lets Lua reject old manifests whose source-size fingerprint matches
 * but whose cached frames cover only the beginning of the MP4. */
API double video_get_duration(const char *path) {
    VideoHandle *v = (VideoHandle *)video_open(path);
    if (!v) return 0.0;
    double duration = v->duration_seconds;
    video_release(v);
    return duration;
}

API int video_get_frame(void *handle, uint8_t *out_bgra, double *out_pts) {
    VideoHandle *v = (VideoHandle *)handle;
    if (!v || !out_bgra) return -1;

    for (;;) {
        int receive_ret = avcodec_receive_frame(v->codec_ctx, v->frame);

        if (receive_ret == 0) {
            if (v->frame->width != v->source_width
                || v->frame->height != v->source_height) {
                av_frame_unref(v->frame);
                return -1;
            }

            v->sws_ctx = sws_getCachedContext(
                v->sws_ctx,
                v->source_width,
                v->source_height,
                (enum AVPixelFormat)v->frame->format,
                v->width,
                v->height,
                AV_PIX_FMT_BGRA,
                SWS_FAST_BILINEAR,
                NULL,
                NULL,
                NULL
            );
            if (!v->sws_ctx) {
                av_frame_unref(v->frame);
                v->last_error = AVERROR(ENOMEM);
                return -1;
            }

            int rows = sws_scale(
                v->sws_ctx,
                (const uint8_t *const *)v->frame->data,
                v->frame->linesize,
                0,
                v->source_height,
                v->rgba_frame->data,
                v->rgba_frame->linesize
            );
            if (rows != v->height) {
                av_frame_unref(v->frame);
                v->last_error = AVERROR_EXTERNAL;
                return -1;
            }

            memcpy(out_bgra, v->rgba_buffer, (size_t)v->rgba_buffer_size);

            if (out_pts) {
                AVStream *stream = v->fmt_ctx->streams[v->video_stream_index];
                int64_t timestamp = v->frame->best_effort_timestamp;
                if (timestamp == AV_NOPTS_VALUE) timestamp = v->frame->pts;

                if (timestamp == AV_NOPTS_VALUE) {
                    *out_pts = 0.0;
                } else {
                    int64_t stream_start =
                        stream->start_time == AV_NOPTS_VALUE ? 0 : stream->start_time;
                    *out_pts = (double)(timestamp - stream_start)
                        * av_q2d(stream->time_base);
                }
            }

            av_frame_unref(v->frame);
            return 1;
        }

        if (receive_ret == AVERROR_EOF) return 0;
        if (receive_ret != AVERROR(EAGAIN)) {
            v->last_error = receive_ret;
            return -1;
        }

        if (v->input_eof) {
            if (v->flush_sent) return 0;

            int flush_ret = avcodec_send_packet(v->codec_ctx, NULL);
            if (flush_ret < 0 && flush_ret != AVERROR_EOF) return -1;
            v->flush_sent = 1;
            continue;
        }

        int read_ret;
        for (;;) {
            read_ret = av_read_frame(v->fmt_ctx, v->packet);
            if (read_ret < 0) break;

            if (v->packet->stream_index != v->video_stream_index) {
                av_packet_unref(v->packet);
                continue;
            }

            int send_ret = avcodec_send_packet(v->codec_ctx, v->packet);
            av_packet_unref(v->packet);
            if (send_ret < 0) {
                v->last_error = send_ret;
                return -1;
            }
            break;
        }

        if (read_ret == AVERROR_EOF) {
            v->input_eof = 1;
        } else if (read_ret < 0) {
            v->last_error = read_ret;
            return -1;
        }
    }
}


/*
 * Asynchronous decode-ahead API.
 * FFmpeg state is owned exclusively by the worker thread. Lua only polls
 * completed RGBA frames; ImGui texture creation remains on the Lua thread.
 */
#ifdef _WIN32
#define VIDEO_ASYNC_MAX_QUEUE_CAPACITY 8
#define VIDEO_ASYNC_QUEUE_MEMORY_BUDGET (32 * 1024 * 1024)

typedef struct {
    uint8_t *rgba;
    double pts;
} VideoAsyncSlot;

typedef struct {
    HANDLE thread;
    CRITICAL_SECTION lock;
    volatile LONG stop;
    volatile LONG status; /* 0=opening, 1=ready, -1=error */
    volatile LONG eof;
    volatile LONG failed;
    VideoHandle *decoder;
    int width;
    int height;
    int frame_bytes;
    double duration_seconds;
    int decoder_error;
    int queue_capacity;
    VideoAsyncSlot slots[VIDEO_ASYNC_MAX_QUEUE_CAPACITY];
    int head;
    int tail;
    int count;
} VideoAsync;

static DWORD WINAPI video_async_worker(LPVOID opaque) {
    VideoAsync *a = (VideoAsync *)opaque;
    a->decoder = NULL;
    /* The path is copied into the async object immediately after this struct. */
    const char *path = (const char *)(a + 1);
    VideoHandle *decoder = (VideoHandle *)video_open(path);
    if (!decoder) {
        InterlockedExchange(&a->status, -1);
        InterlockedExchange(&a->eof, 1);
        return 0;
    }

    a->width = decoder->width;
    a->height = decoder->height;
    a->duration_seconds = decoder->duration_seconds;
    a->frame_bytes = decoder->rgba_buffer_size;
    a->queue_capacity = VIDEO_ASYNC_QUEUE_MEMORY_BUDGET / a->frame_bytes;
    if (a->queue_capacity < 2) a->queue_capacity = 2;
    if (a->queue_capacity > VIDEO_ASYNC_MAX_QUEUE_CAPACITY)
        a->queue_capacity = VIDEO_ASYNC_MAX_QUEUE_CAPACITY;
    for (int i = 0; i < a->queue_capacity; ++i) {
        a->slots[i].rgba = (uint8_t *)malloc((size_t)a->frame_bytes);
        if (!a->slots[i].rgba) {
            for (int j = 0; j < i; ++j) {
                free(a->slots[j].rgba);
                a->slots[j].rgba = NULL;
            }
            video_release(decoder);
            InterlockedExchange(&a->status, -1);
            InterlockedExchange(&a->eof, 1);
            return 0;
        }
    }

    uint8_t *scratch = (uint8_t *)malloc((size_t)a->frame_bytes);
    if (!scratch) {
        for (int i = 0; i < a->queue_capacity; ++i) {
            free(a->slots[i].rgba);
            a->slots[i].rgba = NULL;
        }
        video_release(decoder);
        InterlockedExchange(&a->status, -1);
        InterlockedExchange(&a->eof, 1);
        return 0;
    }

    InterlockedExchange(&a->status, 1);
    while (InterlockedCompareExchange(&a->stop, 0, 0) == 0) {
        EnterCriticalSection(&a->lock);
        int full = a->count >= a->queue_capacity;
        LeaveCriticalSection(&a->lock);
        if (full) {
            Sleep(1);
            continue;
        }

        double pts = 0.0;
        int result = video_get_frame(decoder, scratch, &pts);
        if (result == 1) {
            EnterCriticalSection(&a->lock);
            if (InterlockedCompareExchange(&a->stop, 0, 0) == 0
                && a->count < a->queue_capacity) {
                VideoAsyncSlot *slot = &a->slots[a->tail];
                memcpy(slot->rgba, scratch, (size_t)a->frame_bytes);
                slot->pts = pts;
                a->tail = (a->tail + 1) % a->queue_capacity;
                a->count++;
            }
            LeaveCriticalSection(&a->lock);
        } else if (result == 0) {
            break;
        } else {
            a->decoder_error = decoder->last_error;
            InterlockedExchange(&a->failed, 1);
            break;
        }
    }

    free(scratch);
    video_release(decoder);
    a->decoder = NULL;
    InterlockedExchange(&a->eof, 1);
    return 0;
}

API void *video_async_open(const char *path) {
    if (!path || !path[0]) return NULL;
    size_t path_len = strlen(path) + 1;
    VideoAsync *a = (VideoAsync *)calloc(1, sizeof(VideoAsync) + path_len);
    if (!a) return NULL;
    InitializeCriticalSection(&a->lock);
    memcpy((char *)(a + 1), path, path_len);
    a->thread = CreateThread(NULL, 0, video_async_worker, a, 0, NULL);
    if (!a->thread) {
        DeleteCriticalSection(&a->lock);
        free(a);
        return NULL;
    }
    return a;
}

API int video_async_status(void *handle) {
    VideoAsync *a = (VideoAsync *)handle;
    return a ? (int)InterlockedCompareExchange(&a->status, 0, 0) : -1;
}

API int video_async_width(void *handle) {
    VideoAsync *a = (VideoAsync *)handle;
    return a && video_async_status(a) == 1 ? a->width : 0;
}

API int video_async_height(void *handle) {
    VideoAsync *a = (VideoAsync *)handle;
    return a && video_async_status(a) == 1 ? a->height : 0;
}

API double video_async_duration(void *handle) {
    VideoAsync *a = (VideoAsync *)handle;
    return a && video_async_status(a) == 1 ? a->duration_seconds : 0.0;
}

/* 1=frame copied, 0=no frame currently ready, -1=decoder error, -2=buffer too small. */
API int video_async_poll(void *handle, uint8_t *out_rgba, int capacity, double *out_pts) {
    VideoAsync *a = (VideoAsync *)handle;
    if (!a || !out_rgba) return -1;
    if (video_async_status(a) == 0) return 0;
    if (video_async_status(a) < 0) return -1;

    EnterCriticalSection(&a->lock);
    if (a->count == 0) {
        int failed = InterlockedCompareExchange(&a->failed, 0, 0) != 0;
        LeaveCriticalSection(&a->lock);
        return failed ? -1 : 0;
    }
    if (capacity < a->frame_bytes) {
        LeaveCriticalSection(&a->lock);
        return -2;
    }

    VideoAsyncSlot *slot = &a->slots[a->head];
    memcpy(out_rgba, slot->rgba, (size_t)a->frame_bytes);
    if (out_pts) *out_pts = slot->pts;
    a->head = (a->head + 1) % a->queue_capacity;
    a->count--;
    LeaveCriticalSection(&a->lock);
    return 1;
}

API int video_async_finished(void *handle) {
    VideoAsync *a = (VideoAsync *)handle;
    if (!a || !InterlockedCompareExchange(&a->eof, 0, 0)) return 0;
    EnterCriticalSection(&a->lock);
    int finished = a->count == 0;
    int failed = InterlockedCompareExchange(&a->failed, 0, 0) != 0;
    LeaveCriticalSection(&a->lock);
    if (!finished) return 0;
    return failed ? -1 : 1;
}

API void video_async_close(void *handle) {
    VideoAsync *a = (VideoAsync *)handle;
    if (!a) return;
    InterlockedExchange(&a->stop, 1);
    if (a->thread) {
        WaitForSingleObject(a->thread, INFINITE);
        CloseHandle(a->thread);
    }
    for (int i = 0; i < a->queue_capacity; ++i) free(a->slots[i].rgba);
    DeleteCriticalSection(&a->lock);
    free(a);
}
#else
API void *video_async_open(const char *path) { (void)path; return NULL; }
API int video_async_status(void *handle) { (void)handle; return -1; }
API int video_async_width(void *handle) { (void)handle; return 0; }
API int video_async_height(void *handle) { (void)handle; return 0; }
API double video_async_duration(void *handle) { (void)handle; return 0.0; }
API int video_async_poll(void *handle, uint8_t *out, int cap, double *pts) {
    (void)handle; (void)out; (void)cap; (void)pts; return -1;
}
API int video_async_finished(void *handle) { (void)handle; return 1; }
API void video_async_close(void *handle) { (void)handle; }
#endif


/* Convert one decoded BGRA frame to a top-down 32-bit BMP in caller memory.
 * Returns the number of bytes written, or 0 when the output buffer is too small.
 * BMP is used because MoonLoader's ImGui wrapper exposes CreateTextureFromMemory,
 * not a raw-RGBA texture constructor.
 */
static void write_u16_le(uint8_t *p, uint16_t value) {
    p[0] = (uint8_t)(value & 0xff);
    p[1] = (uint8_t)((value >> 8) & 0xff);
}

static void write_u32_le(uint8_t *p, uint32_t value) {
    p[0] = (uint8_t)(value & 0xff);
    p[1] = (uint8_t)((value >> 8) & 0xff);
    p[2] = (uint8_t)((value >> 16) & 0xff);
    p[3] = (uint8_t)((value >> 24) & 0xff);
}

/* Encode decoded BGRA pixels into a compact standalone PNG frame. */
API int video_rgba_to_png(const uint8_t *bgra, int width, int height,
                          uint8_t *out_png, int out_capacity) {
    if (!bgra || !out_png || width <= 0 || height <= 0
        || (int64_t)width * height > VIDEO_MAX_PIXELS || out_capacity <= 0) return 0;
    const AVCodec *codec = avcodec_find_encoder(AV_CODEC_ID_PNG);
    if (!codec) return 0;
    AVCodecContext *ctx = avcodec_alloc_context3(codec);
    AVFrame *frame = av_frame_alloc();
    AVPacket *packet = av_packet_alloc();
    int result = 0;
    if (!ctx || !frame || !packet) goto cleanup;
    ctx->width = width; ctx->height = height; ctx->pix_fmt = AV_PIX_FMT_RGB24;
    ctx->time_base = (AVRational){1, 1}; ctx->compression_level = 6;
    if (avcodec_open2(ctx, codec, NULL) < 0) goto cleanup;
    frame->format = ctx->pix_fmt; frame->width = width; frame->height = height;
    if (av_frame_get_buffer(frame, 32) < 0 || av_frame_make_writable(frame) < 0) goto cleanup;
    for (int y = 0; y < height; ++y) {
        const uint8_t *src = bgra + (size_t)y * (size_t)width * 4;
        uint8_t *dst = frame->data[0] + (size_t)y * (size_t)frame->linesize[0];
        for (int x = 0; x < width; ++x) {
            dst[x*3] = src[x*4+2]; dst[x*3+1] = src[x*4+1]; dst[x*3+2] = src[x*4];
        }
    }
    if (avcodec_send_frame(ctx, frame) < 0 || avcodec_receive_packet(ctx, packet) < 0) goto cleanup;
    if (packet->size <= 0 || packet->size > out_capacity) goto cleanup;
    memcpy(out_png, packet->data, (size_t)packet->size); result = packet->size;
cleanup:
    if (packet) av_packet_free(&packet);
    if (frame) av_frame_free(&frame);
    if (ctx) avcodec_free_context(&ctx);
    return result;
}

API int video_rgba_to_bmp(const uint8_t *rgba, int width, int height,
                          uint8_t *out_bmp, int out_capacity) {
    if (!rgba || !out_bmp || width <= 0 || height <= 0
        || (int64_t)width * height > VIDEO_MAX_PIXELS) return 0;

    int64_t pixel_bytes = (int64_t)width * height * 4;
    int64_t total_bytes = 54 + pixel_bytes;
    if (total_bytes > INT32_MAX || out_capacity < total_bytes) return 0;

    memset(out_bmp, 0, 54);
    out_bmp[0] = 'B';
    out_bmp[1] = 'M';
    write_u32_le(out_bmp + 2, (uint32_t)total_bytes);
    write_u32_le(out_bmp + 10, 54);
    write_u32_le(out_bmp + 14, 40);
    write_u32_le(out_bmp + 18, (uint32_t)width);
    write_u32_le(out_bmp + 22, (uint32_t)(-(int32_t)height));
    write_u16_le(out_bmp + 26, 1);
    write_u16_le(out_bmp + 28, 32);
    write_u32_le(out_bmp + 34, (uint32_t)pixel_bytes);

    /* FFmpeg already produced BGRA, the byte order required by a 32-bit BMP.
       Keep this copy on the game thread linear and cheap; channel conversion
       happens in swscale on the decode worker. */
    memcpy(out_bmp + 54, rgba, (size_t)pixel_bytes);
    return (int)total_bytes;
}

API int video_get_width(void *handle) {
    VideoHandle *v = (VideoHandle *)handle;
    return v ? v->width : 0;
}

API int video_get_height(void *handle) {
    VideoHandle *v = (VideoHandle *)handle;
    return v ? v->height : 0;
}

API void video_close(void *handle) {
    video_release((VideoHandle *)handle);
}
