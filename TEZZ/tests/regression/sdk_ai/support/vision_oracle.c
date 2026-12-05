/* Exercise the production kernels directly, without a replacement runtime. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <math.h>
#include <float.h>
#include "float_bits.h"
#define TZ_CPU_EXPORT
static float *fp(int64_t p) { return (float *)(uintptr_t)p; }
static int32_t *ip(int64_t p) { return (int32_t *)(uintptr_t)p; }
#include "tzcpu/vision.h"

#define P(value) ((int64_t)(uintptr_t)(value))
#define CHECK(condition) do { if (!(condition)) { fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition); return 1; } } while (0)
static int close_value(double actual, double expected) {
  return isfinite(actual) && fabs(actual - expected) <= 0.0002 * fmax(1.0, fabs(expected));
}

static int maxpool_extreme(void) {
  float input[] = {-FLT_MAX, -2e30f, -INFINITY, -3e30f}, out = 13;
  int32_t mask = -7;
  CHECK(tz_cpu_maxpool2d_f32(P(input), P(&out), P(&mask), 1, 1, 2, 2, 2, 2, 1) == 0);
  CHECK(out == input[1] && mask == 1);
  return 0;
}

static int maxpool_backward(void) {
  float input[] = {0, 1, 0, 1, 9, 1, 0, 1, 0};
  float output[4], grad[] = {1, 2, 3, 4}, dx[9];
  int32_t mask[4];
  CHECK(tz_cpu_maxpool2d_f32(P(input), P(output), P(mask), 1, 1, 3, 3, 2, 2, 1) == 0);
  CHECK(tz_cpu_maxpool2d_bwd_f32(P(grad), P(mask), P(dx), 1, 1, 3, 3, 2, 2) == 0);
  for (int j = 0; j < 9; ++j) CHECK(dx[j] == (j == 4 ? 10.0f : 0.0f));
  float negative[] = {-INFINITY, -INFINITY, -INFINITY, -INFINITY};
  CHECK(tz_cpu_maxpool2d_f32(P(negative), P(output), P(mask), 1, 1, 2, 2, 1, 2, 1) == 0);
  CHECK(output[0] == -INFINITY && output[1] == -INFINITY && mask[0] == 0 && mask[1] == 2);
  return 0;
}

static int topk_extreme(void) {
  float input[] = {-FLT_MAX, -2e30f, -INFINITY, -2e30f};
  float out[] = {13, 13, 13, 13, 17};
  int32_t index[] = {-7, -7, -7, -7, -7}, expected[] = {1, 3, 0, 2};
  CHECK(tz_cpu_topk_f32(P(input), P(out), P(index), 4, 7) == 0);
  for (int j = 0; j < 4; ++j) CHECK(index[j] == expected[j] && out[j] == input[expected[j]]);
  CHECK(out[4] == 17 && index[4] == -7);
  CHECK(tz_cpu_topk_f32(P(input), 0, P(index), 4, 1) == 0 && index[0] == 1);
  CHECK(tz_cpu_topk_f32(P(input), P(out), 0, 4, 1) == 0 && out[0] == input[1]);
  return 0;
}

static int masked_softmax(void) {
  float input[] = {-2e9f, -2e9f, NAN, 100, 200, 300}, output[6];
  int32_t mask[] = {1, 1, 0, 0, 0, 0};
  CHECK(tz_cpu_masked_softmax_f32(P(input), P(mask), P(output), 2, 3) == 0);
  CHECK(output[0] == 0.5f && output[1] == 0.5f && output[2] == 0.0f);
  CHECK(output[3] == 0.0f && output[4] == 0.0f && output[5] == 0.0f);
  float unmasked[] = {-FLT_MAX, -FLT_MAX, -FLT_MAX};
  CHECK(tz_cpu_masked_softmax_f32(P(unmasked), 0, P(unmasked), 1, 3) == 0);
  for (int j = 0; j < 3; ++j) CHECK(close_value(unmasked[j], 1.0 / 3));
  return 0;
}

static int kv_negative(void) {
  float cache[] = {11, 12, 13, 14, 15, 16}, added[] = {91, 92};
  CHECK(tz_cpu_kv_cache_update_f32(P(cache + 2), P(added), 1, 1, 2, 2, -1) != 0);
  for (int j = 0; j < 6; ++j) CHECK(cache[j] == 11 + j);
  CHECK(tz_cpu_kv_cache_update_f32(P(cache + 2), P(added), 1, 1, 2, 2, 1) == 0);
  CHECK(cache[4] == 91 && cache[5] == 92 && cache[0] == 11 && cache[1] == 12);
  return 0;
}

static int stride_zero(const char *kind) {
  float input[4] = {1, 2, 3, 4}, weight = 1, out[4] = {17, 17, 17, 17};
  if (!strcmp(kind, "conv_stride_zero")) {
    CHECK(tz_cpu_conv2d_f32(P(input), P(&weight), 0, P(out), 1, 1, 2, 2, 1, 1, 1, 0, 0) != 0);
  } else if (!strcmp(kind, "conv_backward_stride_zero")) {
    CHECK(tz_cpu_conv2d_bwd_f32(P(input), P(input), P(&weight), P(out), 0, 0, 1, 1, 2, 2, 1, 1, 1, 0, 0) != 0);
  } else {
    CHECK(tz_cpu_maxpool2d_f32(P(input), P(out), 0, 1, 1, 2, 2, 1, 1, 0) != 0);
  }
  for (int j = 0; j < 4; ++j) CHECK(out[j] == 17);
  return 0;
}

/* Scalar double precision oracle; finite differences of this objective are
   independent of the production backward loop. */
static double reference_conv(const double *x, const double *w, const double *b, const double *g, double *y) {
  double loss = 0;
  for (int oc = 0; oc < 2; ++oc) for (int oh = 0; oh < 2; ++oh) for (int ow = 0; ow < 2; ++ow) {
    double sum = b[oc];
    for (int ic = 0; ic < 2; ++ic) for (int kh = 0; kh < 2; ++kh) for (int kw = 0; kw < 3; ++kw) {
      int ih = oh * 2 - 1 + kh, iw = ow * 2 - 1 + kw;
      if (ih >= 0 && ih < 3 && iw >= 0 && iw < 4)
        sum += x[(ic * 3 + ih) * 4 + iw] * w[((oc * 2 + ic) * 2 + kh) * 3 + kw];
    }
    int index = (oc * 2 + oh) * 2 + ow;
    if (y) y[index] = sum;
    loss += sum * g[index];
  }
  return loss;
}

static int convolution_oracle(void) {
  double x[24], w[24], b[] = {0.25, -0.5}, g[8], expected[8];
  float xf[24], wf[24], bf[] = {0.25f, -0.5f}, gf[8], out[8], dx[24], dw[24], db[] = {0.5f, 0.5f};
  for (int j = 0; j < 24; ++j) { x[j] = xf[j] = j * 0.125 - 2; w[j] = wf[j] = (j % 7 - 3) * 0.25; dw[j] = 0.25f; dx[j] = 99; }
  for (int j = 0; j < 8; ++j) g[j] = gf[j] = (j - 3) * 0.125;
  reference_conv(x, w, b, g, expected);
  CHECK(tz_cpu_conv2d_f32(P(xf), P(wf), P(bf), P(out), 1, 2, 3, 4, 2, 2, 3, 1, 2) == 0);
  for (int j = 0; j < 8; ++j) CHECK(close_value(out[j], expected[j]));
  CHECK(tz_cpu_conv2d_bwd_f32(P(gf), P(xf), P(wf), P(dx), P(dw), P(db), 1, 2, 3, 4, 2, 2, 3, 1, 2) == 0);
  for (int group = 0; group < 3; ++group) {
    double *values = group == 0 ? x : group == 1 ? w : b;
    float *actual = group == 0 ? dx : group == 1 ? dw : db;
    for (int j = 0; j < (group == 2 ? 2 : 24); ++j) {
      double saved = values[j], h = 0.0001;
      values[j] = saved + h;
      double plus = reference_conv(x, w, b, g, NULL);
      values[j] = saved - h;
      double minus = reference_conv(x, w, b, g, NULL);
      values[j] = saved;
      CHECK(close_value(actual[j], (plus - minus) / (2 * h) + (group == 0 ? 0 : group == 1 ? 0.25 : 0.5)));
    }
  }
  return 0;
}

static int convolution_wide(void) {
  enum { B = 2, IC = 3, H = 4, W = 37, OC = 2, KH = 2, KW = 3, PAD = 3 };
  enum { OH = H + 2 * PAD - KH + 1, OW = W + 2 * PAD - KW + 1 };
  float input[B * IC * H * W + 1], weights[OC * IC * KH * KW + 1];
  float output[B * OC * OH * OW + 2], bias[] = {0.25f, -0.5f};
  float *x = input + 1, *w = weights + 1, *out = output + 1;
  for (int j = 0; j < B * IC * H * W; ++j) x[j] = (j % 17 - 8) * 0.03125f;
  for (int j = 0; j < OC * IC * KH * KW; ++j) w[j] = (j % 7 - 3) * 0.125f;
  w[0] = NAN;
  output[0] = 123.0f;
  output[B * OC * OH * OW + 1] = 456.0f;

  CHECK(tz_cpu_conv2d_f32(P(x), P(w), P(bias), P(out), B, IC, H, W, OC, KH, KW, PAD, 1) == 0);
  CHECK(output[0] == 123.0f && output[B * OC * OH * OW + 1] == 456.0f);
  for (int batch = 0; batch < B; ++batch) for (int oc = 0; oc < OC; ++oc) {
    for (int y = 0; y < OH; ++y) for (int col = 0; col < OW; ++col) {
      double expected = bias[oc];
      for (int ic = 0; ic < IC; ++ic) for (int ky = 0; ky < KH; ++ky) for (int kx = 0; kx < KW; ++kx) {
        int iy = y + ky - PAD, ix = col + kx - PAD;
        if (iy >= 0 && iy < H && ix >= 0 && ix < W)
          expected += (double)x[((batch * IC + ic) * H + iy) * W + ix] * w[((oc * IC + ic) * KH + ky) * KW + kx];
      }
      float actual = out[((batch * OC + oc) * OH + y) * OW + col];
      CHECK(isnan(expected) ? isnan(actual) : close_value(actual, expected));
    }
  }

  // The legacy pointer entry point permits overlapping buffers. Preserve
  // its ordered writes when the destination starts inside the input.
  float shared[38] = {1}, scale = -2;
  CHECK(tz_cpu_conv2d_f32(P(shared), P(&scale), 0, P(shared + 1), 1, 1, 1, 37, 1, 1, 1, 0, 1) == 0);
  for (int j = 1; j <= 37; ++j) CHECK(shared[j] == shared[j - 1] * scale);
  return 0;
}

static int convolution_backward_wide(void) {
  enum { B = 2, IC = 2, H = 4, W = 37, OC = 3, KH = 2, KW = 3, PAD = 3 };
  enum { OH = H + 2 * PAD - KH + 1, OW = W + 2 * PAD - KW + 1 };
  enum { NX = B * IC * H * W, NW = OC * IC * KH * KW, NY = B * OC * OH * OW };
  float x[NX], w[NW], dy[NY], dx[NX + 2], dw[NW], db[OC];
  double expected_dx[NX] = {0}, expected_dw[NW] = {0}, expected_db[OC] = {0};
  for (int i = 0; i < NX; ++i) x[i] = (i % 17 - 8) * 0.03125f;
  for (int i = 0; i < NW; ++i) w[i] = (i % 7 - 3) * 0.125f;
  for (int i = 0; i < NY; ++i) dy[i] = (i % 13 - 6) * 0.0625f;
  // The first upstream row is all padding. Only the bias gradient sees it.
  dy[0] = NAN;
  for (int batch = 0; batch < B; ++batch) for (int oc = 0; oc < OC; ++oc) {
    for (int oh = 0; oh < OH; ++oh) for (int ow = 0; ow < OW; ++ow) {
      double grad = dy[((batch * OC + oc) * OH + oh) * OW + ow];
      expected_db[oc] += grad;
      for (int ic = 0; ic < IC; ++ic) for (int kh = 0; kh < KH; ++kh) for (int kw = 0; kw < KW; ++kw) {
        int ih = oh + kh - PAD, iw = ow + kw - PAD;
        if (ih < 0 || ih >= H || iw < 0 || iw >= W) continue;
        int input = ((batch * IC + ic) * H + ih) * W + iw;
        int tap = ((oc * IC + ic) * KH + kh) * KW + kw;
        expected_dx[input] += grad * w[tap];
        expected_dw[tap] += grad * x[input];
      }
    }
  }
  for (int i = 0; i < NX + 2; ++i) dx[i] = 19;
  for (int i = 0; i < NW; ++i) dw[i] = 0.25f;
  for (int i = 0; i < OC; ++i) db[i] = -0.5f;
  CHECK(tz_cpu_conv2d_bwd_f32(P(dy), P(x), P(w), P(dx + 1), P(dw), P(db), B, IC, H, W, OC, KH, KW, PAD, 1) == 0);
  CHECK(dx[0] == 19 && dx[NX + 1] == 19);
  for (int i = 0; i < NX; ++i) CHECK(dx[i + 1] == expected_dx[i]);
  for (int i = 0; i < NW; ++i) CHECK(dw[i] == 0.25 + expected_dw[i]);
  for (int i = 0; i < OC; ++i) CHECK(isnan(expected_db[i]) ? isnan(db[i]) : db[i] == -0.5 + expected_db[i]);

  CHECK(tn_cpu_conv2d_bwd_f32(P(dy), P(x), P(w), P(dx + 1), 0, 0, B, IC, H, W, OC, KH, KW, PAD, 1, 1) == 0);
  for (int i = 0; i < NX; ++i) CHECK(dx[i + 1] == 2 * expected_dx[i]);
  CHECK(tz_cpu_conv2d_bwd_f32(P(dy), P(x), P(w), 0, P(dw), 0, B, IC, H, W, OC, KH, KW, PAD, 1) == 0);
  for (int i = 0; i < NW; ++i) CHECK(dw[i] == 0.25 + 2 * expected_dw[i]);

  // A legacy destination can alias a weight. Its updates must remain
  // visible to each following input-gradient addition.
  float shared_weight = 2;
  for (int i = 0; i < W; ++i) x[i] = dy[i] = 1;
  CHECK(tz_cpu_conv2d_bwd_f32(P(dy), P(x), P(&shared_weight), P(dx), P(&shared_weight), 0,
                            1, 1, 1, W, 1, 1, 1, 0, 1) == 0);
  for (int i = 0; i < W; ++i) CHECK(dx[i] == i + 3);
  CHECK(shared_weight == W + 2);
  return 0;
}

static int invalid_dimensions(const char *kind) {
  float value[4] = {17, 17, 17, 17};
  int32_t mask[4] = {0, 0, 0, 0};
  int64_t p = P(value), m = P(mask);
  if (!strcmp(kind, "conv_dimensions")) {
    CHECK(tz_cpu_conv2d_f32(p, p, 0, p, -1, 1, 1, 1, 1, 1, 1, 0, 1) != 0);
    CHECK(tz_cpu_conv2d_f32(p, p, 0, p, 1, 1, 2, 2, 1, 3, 3, 0, 2) != 0);
    CHECK(tz_cpu_conv2d_f32(p, p, 0, p, INT64_MAX, 2, 2, 2, 1, 1, 1, 0, 1) != 0);
    CHECK(tz_cpu_conv2d_f32(p, p, 0, p, 1, 1, 1, 1, 1, 1, 1, INT64_MAX, 1) != 0);
    CHECK(tz_cpu_conv2d_f32(0, p, 0, p, 1, 1, 1, 1, 1, 1, 1, 0, 1) != 0);
  } else if (!strcmp(kind, "conv_backward_dimensions")) {
    CHECK(tz_cpu_conv2d_bwd_f32(p, p, p, p, p, p, 1, -1, 1, 1, 1, 1, 1, 0, 1) != 0);
    CHECK(tz_cpu_conv2d_bwd_f32(p, p, p, p, p, p, INT64_MAX, 2, 2, 2, 1, 1, 1, 0, 1) != 0);
    CHECK(tz_cpu_conv2d_bwd_f32(p, p, p, p, p, p, 1, 1, 1, 1, 1, 1, 1, INT64_MAX, 1) != 0);
    CHECK(tz_cpu_conv2d_bwd_f32(0, p, p, p, p, p, 1, 1, 1, 1, 1, 1, 1, 0, 1) != 0);
  } else if (!strcmp(kind, "pool_dimensions")) {
    CHECK(tz_cpu_maxpool2d_f32(p, p, m, -1, 1, 2, 2, 1, 1, 1) != 0);
    CHECK(tz_cpu_maxpool2d_f32(p, p, m, 1, 1, 2, 2, 3, 3, 2) != 0);
    CHECK(tz_cpu_maxpool2d_f32(p, p, m, INT64_MAX, 2, 2, 2, 1, 1, 1) != 0);
    CHECK(tz_cpu_maxpool2d_f32(p, p, m, 1, 1, 65536, 65536, 1, 1, 1) != 0);
    CHECK(tz_cpu_maxpool2d_f32(0, p, m, 1, 1, 1, 1, 1, 1, 1) != 0);
  } else if (!strcmp(kind, "pool_backward_dimensions")) {
    CHECK(tz_cpu_maxpool2d_bwd_f32(p, m, p, -1, 1, 2, 2, 1, 1) != 0);
    CHECK(tz_cpu_maxpool2d_bwd_f32(p, m, p, 1, 1, 2, 2, INT64_MAX, 2) != 0);
    CHECK(tz_cpu_maxpool2d_bwd_f32(p, m, p, 1, 1, 65536, 65536, 1, 1) != 0);
  } else if (!strcmp(kind, "topk_dimensions")) {
    CHECK(tz_cpu_topk_f32(p, p, m, 4, -1) != 0);
    CHECK(tz_cpu_topk_f32(p, p, m, -1, 1) != 0);
    CHECK(tz_cpu_topk_f32(p, p, m, INT64_MAX, 1) != 0);
    CHECK(tz_cpu_topk_f32(p, p, m, (int64_t)INT32_MAX + 2, 1) != 0);
    CHECK(tz_cpu_topk_f32(0, p, m, 1, 1) != 0);
  } else if (!strcmp(kind, "masked_dimensions")) {
    CHECK(tz_cpu_masked_softmax_f32(p, m, p, -1, 1) != 0);
    CHECK(tz_cpu_masked_softmax_f32(p, m, p, 1, 0) != 0);
    CHECK(tz_cpu_masked_softmax_f32(p, m, p, INT64_MAX, 2) != 0);
    CHECK(tz_cpu_masked_softmax_f32(0, m, p, 1, 1) != 0);
  } else {
    CHECK(tz_cpu_kv_cache_update_f32(p, p, -1, 1, 1, 1, 0) != 0);
    CHECK(tz_cpu_kv_cache_update_f32(p, p, INT64_MAX, 2, 1, 1, 0) != 0);
    CHECK(tz_cpu_kv_cache_update_f32(p, p, 1, 1, INT64_MAX, 2, 0) != 0);
    CHECK(tz_cpu_kv_cache_update_f32(0, p, 1, 1, 1, 1, 0) != 0);
  }
  for (int j = 0; j < 4; ++j) CHECK(value[j] == 17);
  return 0;
}

int main(int argc, char **argv) {
  if (argc != 2) return 2;
  const char *name = argv[1];
  if (!strcmp(name, "maxpool_extreme")) return maxpool_extreme();
  if (!strcmp(name, "maxpool_backward")) return maxpool_backward();
  if (!strcmp(name, "topk_extreme")) return topk_extreme();
  if (!strcmp(name, "masked_softmax")) return masked_softmax();
  if (!strcmp(name, "kv_negative")) return kv_negative();
  if (strstr(name, "stride_zero")) return stride_zero(name);
  if (!strcmp(name, "convolution_oracle")) return convolution_oracle();
  if (!strcmp(name, "convolution_wide")) return convolution_wide();
  if (!strcmp(name, "convolution_backward_wide")) return convolution_backward_wide();
  if (strstr(name, "dimensions")) return invalid_dimensions(name);
  return 2;
}
