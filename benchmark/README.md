# Can the model point at the right row?

Run this test against a local model server before trying any screenshots of your own. Each of nine requests sends the same synthetic screenshot with one short instruction. The model sees only the pixels and the instruction. The test never reads your desktop, moves your mouse, or calls a cloud model.

![Synthetic Files window with five files and four folders](desktop.png)

## Run it

Start the local vision server as shown in [GUIDE.txt](../GUIDE.txt). For a first-request measurement, start a fresh server and wait for it to become ready. From the repository root in PowerShell, run

```powershell
$env:FREEFALL_LOCAL_URL = "http://127.0.0.1:8080/v1"
$env:FREEFALL_LOCAL_MODEL = "northcua-nano"
$env:FREEFALL_LOCAL_PLANNER_MODEL = ""
python -m benchmark
```

This uses the same Python client and prompt as Local mode. It has no additional Python dependencies. A successful run returns exit code 0 if all nine predictions land inside their targets. Any miss or failed call returns a nonzero exit code. Standard output contains the JSON report, while progress goes to standard error.

## Read the result

- **Hits** count points inside the five selectable file rows and four sidebar rows in [the practice desktop](../freefall/static/desk.js). Each label appears in one task. Rows are large, so even a point away from the center can count as a hit.
- **First request** measures the first call after starting the test. Server startup and loading are separate. A server that has already handled requests may have a warm cache.
- **Warm median** measures elapsed time for the remaining calls that returned a valid point, including misses. Errors count against accuracy. The report gives the number of timing samples.
- **Scope** is one 1200 × 680 image with nine visible labels. An inference server may cache the image. New screens can be slower. This test does not measure general desktop accuracy, multistep completion, or performance on real user data.

## Measured example on one Windows machine

On an RTX 5070 Ti (16 GB), NorthCUA Nano 9B Q6_K with its F16 vision projector hit **9 of 9 targets** twice on this same image. [The raw measurements](rtx-5070-ti.json) include every predicted point. The first implementation accepted only five targets because it rejected four responses in two unexpected formats. These results use the revised parser. This is a regression check on a known fixture.

| Measurement | Observed value |
| --- | ---: |
| Fresh server process to ready | 3.47 s |
| First prediction after ready | 736 ms |
| Median of the next eight calls | 447.5 ms |
| Median of calls 2 through 9 on the repeat | 432.5 ms |
| Peak GPU memory above initial usage | 8,127 MiB |

The server ran llama.cpp b13004 with CUDA, an 8,192-token context, one slot, all layers requested on GPU, and no separate planner. The weights were read to verify SHA-256 immediately before launch, so the file cache could be warm. Startup excludes the download and hash check. VRAM is a sampled system-wide estimate from NVIDIA's memory-used counter at approximately 0.4-second intervals. Other applications can affect it. Timings include the local Python client and model call, excluding UI animation and human review.

[Model files](https://huggingface.co/mradermacher/NorthCUA-Nano-GGUF/tree/42a3ff34fb13e5f8c57497d17807033f996ac765) were downloaded separately. The checkpoint is not included here.
