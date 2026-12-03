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
    int width;              /* output dimensions sent to Lua/ImGui */
    int height;
    int source_width;       /* coded dimensions from the input stream */
    int source_height;
    int input_eof;
    int flush_sent;
} VideoHandle;

static void video_release(VideoHandle *v) {
    if (!v) return;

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

    /* Preserve the video's original pixel dimensions exactly.
       Do not downscale, crop, or resize decoded frames: output dimensions
       must match the source dimensions supplied by the video stream. */
    v->width = v->source_width;
    v->height = v->source_height;

    v->frame = av_frame_alloc();
    v->rgba_frame = av_frame_alloc();
    v->packet = av_packet_alloc();
    if (!v->frame || !v->rgba_frame || !v->packet) {
        video_release(v);
        return NULL;
    }

    /* Output is written directly into Lua's reusable frame buffer.
       BGRA matches the byte order expected by 32-bit BMP texture loaders. */
    if (av_image_get_buffer_size(AV_PIX_FMT_BGRA, v->width, v->height, 1) <= 0) {
        video_release(v);
        return NULL;
    }

    return v;
}

API int video_get_frame(void *handle, uint8_t *out_rgba, double *out_pts) {
    VideoHandle *v = (VideoHandle *)handle;
    if (!v || !out_rgba) return -1;

    for (;;) {
        int receive_ret = avcodec_receive_frame(v->codec_ctx, v->frame);

        if (receive_ret == 0) {
            if (v->frame->width != v->source_width
                || v->frame->height != v->source_height) {
                av_frame_unref(v->frame);
                return -1;
            }

            if (av_image_fill_arrays(
                    v->rgba_frame->data,
                    v->rgba_frame->linesize,
                    out_rgba,
                    AV_PIX_FMT_BGRA,
                    v->width,
                    v->height,
                    1) < 0) {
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
                return -1;
            }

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
        if (receive_ret != AVERROR(EAGAIN)) return -1;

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
            if (send_ret < 0) return -1;
            break;
        }

        if (read_ret == AVERROR_EOF) {
            v->input_eof = 1;
        } else if (read_ret < 0) {
            return -1;
        }
    }
}


/* Rewind an already-open decoder for gap-minimized looping.
 * Keeping the demuxer/codec contexts alive avoids reopening the file and
 * reallocating decoder state at every end-of-stream. Returns 1 on success.
 */
API int video_rewind(void *handle) {
    VideoHandle *v = (VideoHandle *)handle;
    if (!v || !v->fmt_ctx || !v->codec_ctx || v->video_stream_index < 0)
        return 0;

    AVStream *stream = v->fmt_ctx->streams[v->video_stream_index];
    int64_t target = stream->start_time == AV_NOPTS_VALUE ? 0 : stream->start_time;
    if (av_seek_frame(v->fmt_ctx, v->video_stream_index, target, AVSEEK_FLAG_BACKWARD) < 0)
        return 0;

    avcodec_flush_buffers(v->codec_ctx);
    avformat_flush(v->fmt_ctx);
    if (v->packet) av_packet_unref(v->packet);
    if (v->frame) av_frame_unref(v->frame);
    if (v->rgba_frame) av_frame_unref(v->rgba_frame);
    v->input_eof = 0;
    v->flush_sent = 0;
    return 1;
}


/* Wrap one decoded BGRA frame in a top-down 32-bit BMP header in caller memory.
 * Pixel bytes are already in BMP's BGRA byte order, so this avoids a full-frame
 * channel-swizzle pass. Returns byte count, or 0 if output capacity is too small.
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
