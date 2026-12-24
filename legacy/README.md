# Original Karaoke player recovery

Recovered on 2026-12-24 from the Mainframe webroot backup on Paul's Mac.

- `original-karaoke.html`: the complete original player, including its mixer, recording controls, lyrics, and 24 theme definitions.
- `theme-naming.html`: the wallpaper-naming interface.

Original public URLs:

- https://stream.tracktomix.com/karaoke.html
- https://stream.tracktomix.com/theme-naming.html

Both returned HTTP 404 when checked on 2026-12-24. The older sslip.io URL timed out.

The player references `/karaoke-bg-<theme>.png` for disco, neon, retro, midnight, sunset, ocean, forest, gold, cherry, violet, candy, fire, ice, space, arcade, jazz, tropical, cyber, rose, royal, mint, autumn, mono, and party. Those PNG files and the `/karaoke-thumbs/` JPEGs were not present in the recovered webroot backup. The CSS color treatments and all asset filenames remain intact in the HTML.
