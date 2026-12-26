# Backing vocals are split from the vocals track, not from the song

Karaoke models are trained to take the lead vocal out of a whole song. We run one on the vocals track the separation model already made: the lead is what it finds there, and the backing vocals are the vocals minus the lead. So lead plus backing is exactly the vocals, the instrumental is untouched, and a karaoke made earlier can be split without separating it again.

## Considered Options

- **Run the karaoke model on the song:** closer to what it was trained on, but its lead and our vocals come from two models, and the difference between them would end up in the backing vocals. Judge again if listening shows the split is poor.
