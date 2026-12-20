version "4.10"

// Test-only: scripted "tour" of a map for automated screenshots.
// Scenes change every SCENE seconds of map time; tools/launch_test.ps1 -Tour captures the window
// in the middle of each one. Never shipped in neon-doom.pk3.
class NeonTestHandler : EventHandler
{
	const SCENE = 4 * TICRATE;

	override void WorldTick()
	{
		PlayerInfo p = players[consoleplayer];
		if (!p || !p.mo)
			return;
		int t = level.maptime;

		if (t == 1)
		{
			p.cheats |= CF_GODMODE | CF_NOTARGET;
			// fill the status bar's key slots (a card, a skull, a card) and the ammo table
			p.mo.GiveInventory("BlueCard", 1);
			p.mo.GiveInventory("YellowSkull", 1);
			p.mo.GiveInventory("RedCard", 1);
			p.mo.GiveInventory("Shell", 8);
			Console.Printf("TOUR scene 1: start view, music '%s'", musplaying.name);
			Console.Printf("Picked up the MegaArmor! 0123456789");
			p.mo.pitch = 40;  // try to look down: classic aiming should level it next tic
		}
		else if (t == 3)
		{
			Console.Printf("TOUR player class %s, pitch %.1f after looking down",
				p.mo.GetClassName(), p.mo.pitch);
		}
		else if (t == SCENE)
		{
			Lineup(p.mo);
			Console.Printf("TOUR scene 2: monster lineup");
		}
		else if (t == SCENE * 2)
		{
			GotoSky(p.mo);
		}
		else if (t > SCENE * 2 && t < SCENE * 6 && t % SCENE == 0)
		{
			// look around the horizon at eye level: 90 degrees per scene
			p.mo.angle += 90;
			p.mo.pitch = 0;
			Console.Printf("TOUR sky angle %d", int(p.mo.angle) % 360);
		}
		else if (t == SCENE * 6)
		{
			// DOOM 1 has no super shotgun
			class<Weapon> gun = HasSprite("SHT2A0") ? "SuperShotgun" : "Shotgun";
			p.mo.GiveInventory(gun, 1);
			p.mo.GiveInventory("Shell", 20);
			p.mo.A_SelectWeapon(gun);
			p.mo.pitch = 0;
			Console.Printf("TOUR scene 4: super shotgun");
		}
	}

	void Lineup(Actor pmo)
	{
		// monsters in both games, then DOOM II ones if this IWAD has their sprites
		Array<class<Actor> > kinds;
		kinds.Push("ZombieMan"); kinds.Push("ShotgunGuy"); kinds.Push("DoomImp");
		kinds.Push("Demon"); kinds.Push("Cacodemon"); kinds.Push("BaronOfHell"); kinds.Push("LostSoul");
		if (HasSprite("SKELA1"))
		{
			kinds.Push("Revenant"); kinds.Push("Arachnotron"); kinds.Push("ChaingunGuy");
		}
		int spawned = 0;
		for (int i = 0; i < kinds.Size(); i++)
		{
			double ang = pmo.angle + (i - (kinds.Size() - 1) / 2.0) * 9.0;
			double dist = 260 + (i % 2) * 90;
			Vector3 pos = pmo.Vec3Angle(dist, ang);
			Actor mo = Actor.Spawn(kinds[i], pos, ALLOW_REPLACE);
			if (!mo)
				continue;
			if (!mo.TestMobjLocation())
			{
				mo.Destroy();
				continue;
			}
			mo.SetZ(mo.floorz);
			mo.angle = mo.AngleTo(pmo);
			mo.bDormant = true;
			mo.bInvulnerable = true;
			spawned++;
		}
		Console.Printf("TOUR lineup spawned %d", spawned);
	}

	static bool HasSprite(string lump)
	{
		return Wads.CheckNumForName(lump, Wads.ns_sprites) >= 0;
	}

	void GotoSky(Actor pmo)
	{
		// biggest-ish outdoor sector: first sky-ceiling sector with lots of lines
		Sector best = null;
		int bestLines = 0;
		for (int i = 0; i < level.Sectors.Size(); i++)
		{
			Sector s = level.Sectors[i];
			if (s.GetTexture(Sector.ceiling) == skyflatnum && s.lines.Size() > bestLines)
			{
				best = s;
				bestLines = s.lines.Size();
			}
		}
		if (!best)
		{
			Console.Printf("TOUR scene 3: no sky sector");
			return;
		}
		Vector2 c = best.centerspot;
		pmo.SetOrigin((c, best.floorplane.ZAtPoint(c)), false);
		pmo.pitch = 0;
		Console.Printf("TOUR scene 3: sky (sector %d)", best.Index());
	}
}
