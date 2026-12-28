#version 440
// A dimmed circus tent seen from inside: broad cloth stripes turning slowly around BuggyBot, sound rings
// leaving the red nose while someone talks, and a little confetti.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float time;
    vec2 resolution;
    vec2 center;       // the nose, in pixels
    float energy;      // 0 = idle, 0.4 = waiting for a trigger, 1 = recording / working
    float level;       // microphone level 0..1
    float party;       // how much confetti
    float night;       // 0 = light theme, 1 = dark theme
};

float hash(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x),
               mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

void main() {
    vec2 px = qt_TexCoord0 * resolution;
    vec2 d = px - center;
    float r = length(d);
    float a = atan(d.y, d.x);

    vec3 base = mix(vec3(0.957, 0.929, 0.878), vec3(0.055, 0.050, 0.063), night);
    vec3 cloth = mix(vec3(0.900, 0.560, 0.500), vec3(0.330, 0.050, 0.060), night);
    vec3 red = mix(vec3(0.870, 0.180, 0.150), vec3(0.960, 0.200, 0.160), night);

    // ---- tent cloth: 9 stripe pairs, with folds that sway a little
    float sway = (noise(vec2(a * 3.0, time * 0.12)) - 0.5) * 0.10;
    float s = sin((a + sway + time * 0.012) * 9.0);
    float aa = 9.0 / max(r, 40.0);                       // constant edge softness in pixels
    float stripe = smoothstep(-aa, aa, s);
    float fold = 0.75 + 0.25 * sin((a + sway) * 54.0 + r * 0.002);
    float reach = smoothstep(60.0, 420.0, r) * mix(0.26, 0.50, night) * (0.75 + 0.25 * energy);
    vec3 col = mix(base, cloth, stripe * fold * reach);

    // ---- spotlight on the performer
    vec3 lamp = mix(vec3(0.905, 0.745, 0.680), vec3(0.235, 0.185, 0.195), night);
    col = mix(col, lamp, exp(-r * r / (2.0 * 210.0 * 210.0)) * 0.75);

    // ---- sound rings from the nose
    float loud = energy * (0.12 + 0.88 * level);
    float wave = r * 0.045 - time * (2.0 + 2.5 * energy);
    float ring = pow(0.5 + 0.5 * sin(wave), 12.0) * exp(-r / (150.0 + 260.0 * level)) * smoothstep(60.0, 110.0, r);
    col = mix(col, red, ring * loud * 0.85);

    // ---- confetti, two depths, tumbling as it falls
    for (int i = 0; i < 2; i++) {
        float fi = float(i);
        float cell = 150.0 + 70.0 * fi;
        vec2 q = px + vec2(sin(time * 0.25 + fi * 2.0) * 14.0, -time * (9.0 + 7.0 * fi) * (1.0 + energy));
        vec2 id = floor(q / cell);
        vec2 f = fract(q / cell) - 0.5;
        float h = hash(id + fi * 31.0);
        if (h > 0.62) {
            vec2 o = (vec2(hash(id + 5.1), hash(id + 9.7)) - 0.5) * 0.6;
            float rot = time * (0.3 + h) + h * 40.0;
            vec2 e = (f - o) * cell;
            e = mat2(cos(rot), -sin(rot), sin(rot), cos(rot)) * e;
            e.y /= max(0.25, abs(cos(time * (0.7 + h) + h * 9.0)));
            float bit = 1.0 - smoothstep(-0.8, 0.8, max(abs(e.x) - 4.0, abs(e.y) - 2.6));
            float pick = hash(id + 2.3);
            vec3 c = pick < 0.4 ? red : pick < 0.7 ? mix(vec3(0.10, 0.09, 0.11), vec3(0.93, 0.90, 0.84), night)
                                                   : mix(vec3(0.82, 0.55, 0.10), vec3(0.96, 0.72, 0.28), night);
            col = mix(col, c, bit * mix(0.45, 0.50, night) * (0.6 + 0.4 * energy) * party);
        }
    }

    vec2 v = qt_TexCoord0 - 0.5;
    col *= 1.0 - mix(0.10, 0.45, night) * dot(v, v);
    col += (hash(px + fract(time)) - 0.5) * 0.014;       // grain hides banding
    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0) * qt_Opacity;
}
