# More Than A Karaoke App

It started with a microphone in a Cadillac Optiq.

The visible idea was simple: let someone sing in the car. Open an app on the dashboard, connect a phone, play a backing track, and turn the cabin into a small performance space.

But that was never the part that interested me most.

The deeper question was what happens when a finished song stops being finished. What if a recording could become something the listener participates in? What if the music I had already made could keep opening new doors instead of sitting behind the same play button?

Karaoke became one way to find out.

## The car was not a big phone

The first obstacle was Android itself. A conventional Bluetooth microphone path required a privileged system permission, which made the app impossible to sideload onto an ordinary head unit. The obvious solution was unavailable, so I changed the path.

The phone became a wireless microphone. It connected through the browser and streamed audio to a server built directly into the car app. That removed the need for the privileged Bluetooth permission, a separate microphone, or a special installation. The dashboard and the phone could meet over Wi-Fi instead.

Later, the car learned to advertise itself on the local network so the microphone app could find it automatically. The connection worked. Audio flowed continuously without dropped frames.

Then Android Automotive taught another lesson: when the karaoke app moved into the background, the operating system could freeze its network activity. A connection could appear to exist while the app stopped processing it. Testing the apps on separate displays exposed the problem.

That is the difference between imagining a car experience and actually building one. A car is not just a large phone with a steering wheel. Its operating system, displays, background rules, and physical context all shape what is possible.

## A different kind of karaoke catalog

While the car app was being refined, TrackToMix Karaoke grew into a working content service with search, streaming, playback controls, a microphone mixer, level meters, themes, and recording. A singer could save a performance and open the uploaded recording afterward.

The interface got personality, too. We iterated through wallpapers and visual themes until the player felt less like a bare utility and more like a place. Some of that work was painstaking, and some of it was simply fun. It mattered because participation is an experience, not just an audio route.

But the most important component was not the interface, the microphone, or even the car.

It was the catalog.

A typical karaoke service begins with a finished recording and tries to remove the singer. TrackToMix could begin with my original multitracks. The lead vocal could be taken out while the backing vocals and the rest of the actual recording remained. For a mixed track without separate stems, the system could fall back to vocal suppression. When the stems existed, though, this was not an approximation of the record. It was the record, rearranged around a new performer.

That distinction matters.

I have a 152-release discography, and the multitracks behind it are more than an archive. They are a collection of musical possibilities. A song can be the version everyone knows, but it can also be a backing track, an instrumental, a performance space, or raw material for something that does not exist yet.

A conventional karaoke license can add breadth. Other providers can supply thousands of familiar songs. No other provider can supply a karaoke catalog built directly from this artist's actual multitracks.

That is the differentiator. Not a novelty feature bolted onto a player, but a different relationship between an artist, a catalog, and an audience.

## The app was one doorway

Once I saw the catalog that way, karaoke stopped looking like a destination.

The same underlying idea connects several TrackToMix experiments: give people access to music in forms that a normal stream does not allow. Let them listen differently, perform with it, reshape it, or make something new from it. The multitrack is not merely a larger set of files. It is permission for the recording to have more than one life.

The karaoke backend was built around that flexibility. Local stems were the owned provider. YouTube offered a practical demo and backfill path. A licensed provider was ready to be added without redesigning the application. The architecture recognized that owned music and licensed music could coexist while serving different purposes.

The project was eventually placed on hold along with a broader group of infrastructure work. The service remained alive, appearing in later system checks even while active development paused.

Then, months later, the direction resurfaced in another form: music generation.

## The expensive part that did not work

The next experiment was to deploy MiniMax Music 3 on RunPod and generate a short piece of music from lyrics. The target was modest: a ten-second WAV clip with a fixed prompt, seed, and musical instructions.

It never generated that clip.

The deployment ran into one barrier after another. The server image exposed a REST API but did not match RunPod's original queue-based worker model. GPU settings and model storage had to be corrected. An API key could read account information but could not invoke the endpoint. The account appeared unfunded. A missing compiler component caused Blackwell GPU workers to crash while preparing their kernels.

Eventually, after rebuilding and reconfiguring, a worker really did run. The model server was up. Logs showed that it was ready.

RunPod still would not send it traffic.

Its load balancer checked `/ping` once a second. The model server answered only `/health` and the audio-generation route. Every probe returned 404, so a functioning worker never became eligible to receive the request. The configured health-check setting did not change that gate.

Then the remaining blocker became financial: the prepaid account had been exhausted. The bill was $199.99 for serverless GPU time, with no successful generation to show for it. Workers had started, stopped, restarted, and waited on the wrong health check until the budget was gone.

That belongs in this story because ambitious software does not move in a straight line. A polished player and a working microphone do not make the next step automatic. Sometimes the model is running and the infrastructure still will not let anyone use it. Sometimes the final state is not a demo but an invoice.

The honest result was simple: not ready to generate.

## What the work revealed

It would be easy to measure this whole arc by its unfinished pieces. The car deployment still had platform questions. Lyric synchronization was parked. Broader catalog licensing remained a strategy rather than a completed integration. The RunPod experiment consumed its budget before passing its first test.

But those facts do not erase the central discovery.

A recording does not have to be the end of the creative process. An artist-owned multitrack catalog can support experiences that an ordinary streaming catalog structurally can't. The same music can be preserved exactly as released and still become participatory.

Karaoke made that tangible. It put a microphone in someone's hand and removed my lead vocal from the actual recording. There was suddenly room for somebody else inside the song.

That is why this was always more than a karaoke app.

The car was one setting. The microphone was one interface. Karaoke was one doorway. The larger project is about what becomes possible when the music itself is allowed to open up.
