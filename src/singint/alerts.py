"""Discord moderation alert formatting for SINGINT."""

from datetime import datetime, timezone

import discord

from singint.detection.pipeline import DetectionResult


def build_detection_alert(
    result: DetectionResult,
    guild_id: int,
    *,
    test_mode: bool = True,
) -> discord.Embed:
    """Build a moderation alert without sending it to Discord."""
    song = result.match.candidate.song

    title = "🚨 Potential Rule #1 Violation"

    if test_mode:
        title = f"🧪 [TEST MODE] {title}"

    embed = discord.Embed(
        title=title,
        description="Potential singing detected. Human review required.",
        colour=(
            discord.Colour.orange()
            if test_mode
            else discord.Colour.red()
        ),
        timestamp=datetime.now(timezone.utc),
    )

    embed.add_field(
        name="Song",
        value=discord.utils.escape_markdown(song.title),
        inline=True,
    )

    embed.add_field(
        name="Artist",
        value=discord.utils.escape_markdown(song.artist),
        inline=True,
    )

    embed.add_field(
        name="Similarity",
        value=f"{result.match.score:.2f}%",
        inline=True,
    )

    embed.add_field(
        name="Detection Type",
        value=result.detection_type.value.title(),
        inline=True,
    )

    embed.add_field(
        name="Source Channel",
        value=f"<#{result.channel_id}>",
        inline=True,
    )

    participants = "\n".join(
        f"<@{author_id}>"
        for author_id in sorted(result.participant_ids)
    )

    embed.add_field(
        name=f"Participants ({len(result.participant_ids)})",
        value=participants or "None identified",
        inline=False,
    )

    evidence = "\n".join(
        f"[Message {index}]"
        f"(https://discord.com/channels/"
        f"{guild_id}/{result.channel_id}/{message_id})"
        for index, message_id in enumerate(
            result.message_ids,
            start=1,
        )
    )

    embed.add_field(
        name="Evidence",
        value=evidence or "Unavailable",
        inline=False,
    )

    embed.set_footer(
        text="SINGINT • Singing Intelligence | Human review required"
    )

    return embed