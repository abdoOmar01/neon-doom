// Neon Doom post-process: RGB split, scanlines, vignette, synthwave shadow tint.
// GZDoom provides: InputTexture, TexCoord, FragColor, plus the uniforms
// declared in GLDEFS (strength, ntime).

void main()
{
	vec2 uv = TexCoord;
	vec2 d = uv - vec2(0.5);
	float s = clamp(strength, 0.0, 1.0);

	// chromatic aberration grows toward the screen edges
	vec2 ca = d * (0.006 * s) * (0.4 + dot(d, d) * 2.5);
	vec3 c;
	c.r = texture(InputTexture, uv + ca).r;
	c.g = texture(InputTexture, uv).g;
	c.b = texture(InputTexture, uv - ca).b;

	// scanlines: one dark line every 3 physical pixels, slowly rolling
	float row = gl_FragCoord.y + floor(ntime * 20.0);
	float scan = (mod(row, 3.0) < 1.0) ? 0.80 : 1.0;
	c *= mix(1.0, scan, s * 0.8);

	// lift shadows toward purple, push highlights toward pink-white
	float l = dot(c, vec3(0.299, 0.587, 0.114));
	vec3 shadowTint = vec3(0.045, 0.0, 0.075);
	c += shadowTint * (1.0 - smoothstep(0.0, 0.35, l)) * s;
	c = mix(c, c * vec3(1.06, 0.96, 1.08), s * 0.6);

	// vignette
	float v = 1.0 - dot(d, d) * 1.1;
	c *= mix(1.0, clamp(v, 0.0, 1.0), s);

	FragColor = vec4(c, 1.0);
}
