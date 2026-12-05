# Native HTTPS attachment check on the same MMMU question

[Configuration](mmmu-dev-three-image-grant-probe-https-2026-11-17.toml) ·
[Original blob-transport probe](mmmu-dev-three-image-grant-probe-2026-11-17.md)

The gateway connection and all model settings, prompt, image bytes, and image
order match the original probe. The only experimental change is transport.
Serve the three JPEGs from a temporary public HTTPS origin and mark each URL4
source with `accept=image/jpeg` so the engine treats it as an attachment.
The origin serves only the three generated images from the public MMMU
dataset. Verify every public download by digest before the hosted request.
Record whether the engine fetched the files and whether Gemini's answer
described all three. Together with the upload probe, the workload has at
most one model call and a $0.03 planning budget.

## Result

The first two temporary hostnames did not resolve over the client network
before their readiness deadlines. Neither attempt submitted a URL4 request.
On the third attempt, all three JPEGs were reachable over public HTTPS and
matched their local SHA-256 digests. The grant engine then received one URL4
request with the three annotated URLs and returned HTTP 502 in 2.779 seconds
without a structured problem body. The origin saw the three verification
downloads and no subsequent image downloads during the hosted request. No
model answer or usage report arrived. This probe did not verify image
delivery to Gemini. All temporary tunnels were stopped.

[Hosted request record](results/mmmu-dev-three-image-grant-probe-2026-11-17/https-result-curl.json)
