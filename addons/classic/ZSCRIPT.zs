version "4.10"

// Classic controls, as the original games played: the view stays level (no
// freelook; autoaim handles height), and there is no jumping or crouching.
// Done in the player class rather than with engine settings, so it holds for
// every input device, including touch-screen look on Android ports.
// A separate add-on because it replaces the player class: gameplay mods that
// bring their own player class should be loaded without it.
class NeonPlayer : DoomPlayer
{
	override void CheckPitch()
	{
		if (neon_nofreelook)
		{
			Pitch = 0.;
			return;
		}
		Super.CheckPitch();
	}

	override void CheckJump()
	{
		// still allow swimming up and flying (water, fly cheat), just no jumping
		if (neon_nojump && waterlevel < 2 && !bNoGravity)
		{
			player.cmd.buttons &= ~BT_JUMP;
		}
		Super.CheckJump();
	}

	override void CheckCrouch(bool totallyfrozen)
	{
		if (neon_nojump)
		{
			player.cmd.buttons &= ~BT_CROUCH;
		}
		Super.CheckCrouch(totallyfrozen);
	}
}
