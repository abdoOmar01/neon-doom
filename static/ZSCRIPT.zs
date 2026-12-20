version "4.10"

// Darkens every sector and adds a purple fade when a level starts, so the
// brightmapped neon lines stand out. Controlled by neon_darkness / neon_fog.
class NeonWorldHandler : EventHandler
{
	override void WorldLoaded(WorldEvent e)
	{
		// Saved games already contain the adjusted values.
		if (e.IsSaveGame || e.IsReopen)
			return;

		double k = clamp(neon_darkness, 0.1, 1.0);
		bool fog = neon_fog;
		Color fade = Color(0, 40, 6, 64);

		for (int i = 0; i < level.Sectors.Size(); i++)
		{
			Sector s = level.Sectors[i];
			if (k < 1.0)
				s.SetLightLevel(int(s.lightlevel * k));
			if (fog)
				s.SetFade(fade);
		}
	}
}

// Keeps the post-process shader in sync with the menu options.
class NeonFXHandler : StaticEventHandler
{
	override void UiTick()
	{
		// user cvars must be read through CVar objects for the local player
		CVar fxVar = CVar.GetCVar("neon_fx", players[consoleplayer]);
		CVar strengthVar = CVar.GetCVar("neon_fx_strength", players[consoleplayer]);
		bool on = fxVar ? fxVar.GetBool() : true;
		double strength = strengthVar ? strengthVar.GetFloat() : 0.7;

		PPShader.SetEnabled("NeonFX", on);
		PPShader.SetUniform1f("NeonFX", "strength", strength);
		PPShader.SetUniform1f("NeonFX", "ntime", gametic / double(TICRATE));
	}
}
