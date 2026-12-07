#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void *video_open(const char *path);
int video_get_frame(void *handle, uint8_t *out_rgba, double *out_pts);
int video_rewind(void *handle);
int video_rgba_to_bmp(const uint8_t *rgba, int width, int height,
                      uint8_t *out_bmp, int out_capacity);
int video_get_width(void *handle);
int video_get_height(void *handle);
void video_close(void *handle);

#define REQUIRE(cond, message) do { \
    if (!(cond)) { fprintf(stderr, "FAIL: %s\\n", message); return 1; } \
} while (0)

static int decode_pass(void *handle, int expected_frames, int width, int height) {
    size_t rgba_size = (size_t)width * (size_t)height * 4u;
    uint8_t *rgba = (uint8_t *)malloc(rgba_size);
    uint8_t *bmp = (uint8_t *)malloc(rgba_size + 54u);
    if (!rgba || !bmp) { free(rgba); free(bmp); return -1; }

    int count = 0;
    double previous_pts = -1.0;
    int result = 0;
    for (;;) {
        double pts = 0.0;
        result = video_get_frame(handle, rgba, &pts);
        if (result == 0) break;
        if (result < 0) { result = -2; break; }
        if (count > 0 && pts + 0.0000001 < previous_pts) {
            fprintf(stderr, "PTS moved backwards at frame %d\\n", count);
            result = -3;
            break;
        }
        previous_pts = pts;
        if (count == 0) {
            int bytes = video_rgba_to_bmp(rgba, width, height, bmp,
                                          (int)(rgba_size + 54u));
            if (bytes != (int)(rgba_size + 54u)
                || bmp[0] != 'B' || bmp[1] != 'M'
                || bmp[28] != 32 || bmp[29] != 0) {
                fprintf(stderr, "invalid top-down 32-bit BMP output\\n");
                result = -4;
                break;
            }
        }
        count++;
    }
    if (result == 0 && count != expected_frames) {
        fprintf(stderr, "expected %d frames, decoded %d\\n", expected_frames, count);
        result = -5;
    }
    free(rgba);
    free(bmp);
    return result == 0 ? count : result;
}

int main(int argc, char **argv) {
    if (argc != 3) {
        fprintf(stderr, "usage: %s <fixture.mp4> <expected-frames>\\n", argv[0]);
        return 2;
    }
    int expected = atoi(argv[2]);
    REQUIRE(expected > 0, "expected frame count must be positive");

    void *handle = video_open(argv[1]);
    REQUIRE(handle != NULL, "video_open failed for generated MP4");
    int width = video_get_width(handle);
    int height = video_get_height(handle);
    REQUIRE(width == 64 && height == 48, "source dimensions were not preserved");

    int first = decode_pass(handle, expected, width, height);
    REQUIRE(first == expected, "first full decode pass failed");
    REQUIRE(video_rewind(handle) == 1, "in-place rewind failed");
    int second = decode_pass(handle, expected, width, height);
    video_close(handle);
    REQUIRE(second == expected, "second full decode pass failed after rewind");

    printf("PASS: Linux FFmpeg MP4 decode, %d frames, PTS order, EOF, BMP, rewind\\n",
           expected);
    return 0;
}
