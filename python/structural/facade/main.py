"""
Facade Pattern — Video Processing Service
==========================================
Intent: Provide a simplified interface to a complex subsystem.

Real-world scenario: A video processing pipeline involves many complex
subsystems: transcoding, thumbnail generation, CDN upload, metadata extraction,
and notification dispatch. The Facade hides all this behind a single
`process_video()` call.

Pythonic notes:
- Facade is very natural in Python — just a class that composes subsystems
- __all__ in modules is a module-level facade for what to expose
- contextlib.contextmanager can wrap complex resource management behind
  a simple context manager interface
"""
from __future__ import annotations

import hashlib
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Complex subsystems — each has its own complex API
# ---------------------------------------------------------------------------

@dataclass
class VideoMetadata:
    duration_seconds: float
    width: int
    height: int
    codec: str
    bitrate_kbps: int
    fps: float
    audio_channels: int
    file_size_bytes: int


class MediaProbe:
    """Subsystem 1: Extracts technical metadata from video files."""

    def probe_file(self, file_path: str) -> dict[str, Any]:
        print(f"  [MediaProbe] Analyzing {Path(file_path).name}...")
        time.sleep(0.01)  # simulate I/O
        # In reality: calls ffprobe or similar
        return {
            "format": {"duration": "127.4", "size": "524288000", "bit_rate": "32890"},
            "streams": [
                {"codec_name": "h264", "width": 1920, "height": 1080,
                 "r_frame_rate": "30/1", "bit_rate": "28000"},
                {"codec_name": "aac", "channels": 2, "sample_rate": "44100"},
            ],
        }

    def parse_metadata(self, probe_data: dict[str, Any]) -> VideoMetadata:
        video_stream = next(s for s in probe_data["streams"] if "width" in s)
        audio_stream = next((s for s in probe_data["streams"] if "channels" in s), None)
        fmt = probe_data["format"]
        return VideoMetadata(
            duration_seconds=float(fmt["duration"]),
            width=video_stream["width"],
            height=video_stream["height"],
            codec=video_stream["codec_name"],
            bitrate_kbps=int(video_stream["bit_rate"]) // 1000,
            fps=eval(video_stream["r_frame_rate"]),  # "30/1" → 30.0
            audio_channels=audio_stream["channels"] if audio_stream else 0,
            file_size_bytes=int(fmt["size"]),
        )


class VideoTranscoder:
    """Subsystem 2: Transcodes video to multiple quality levels."""

    QUALITY_PROFILES = {
        "1080p": {"width": 1920, "height": 1080, "bitrate": "5000k", "preset": "slow"},
        "720p":  {"width": 1280, "height": 720,  "bitrate": "2500k", "preset": "medium"},
        "480p":  {"width": 854,  "height": 480,  "bitrate": "1000k", "preset": "fast"},
        "360p":  {"width": 640,  "height": 360,  "bitrate": "500k",  "preset": "veryfast"},
    }

    def transcode(self, input_path: str, output_path: str, profile: str) -> dict[str, Any]:
        params = self.QUALITY_PROFILES[profile]
        print(f"  [Transcoder] {profile}: {params['width']}x{params['height']} "
              f"@ {params['bitrate']} → {Path(output_path).name}")
        time.sleep(0.02)  # simulate transcoding time
        return {
            "output_path": output_path,
            "profile": profile,
            "size_bytes": random.randint(10_000_000, 500_000_000),
            "duration_ms": random.randint(5000, 60000),
        }

    def generate_hls_manifest(self, variants: list[dict[str, Any]]) -> str:
        """Generate an HLS master playlist."""
        lines = ["#EXTM3U", "#EXT-X-VERSION:3"]
        for v in variants:
            profile = self.QUALITY_PROFILES[v["profile"]]
            bandwidth = int(profile["bitrate"].rstrip("k")) * 1000
            lines.append(f'#EXT-X-STREAM-INF:BANDWIDTH={bandwidth},'
                          f'RESOLUTION={profile["width"]}x{profile["height"]}')
            lines.append(f'{v["profile"]}/index.m3u8')
        return "\n".join(lines)


class ThumbnailGenerator:
    """Subsystem 3: Extracts thumbnail frames from video."""

    def extract_frames(
        self, video_path: str, timestamps: list[float], output_dir: str
    ) -> list[str]:
        print(f"  [Thumbnails] Extracting {len(timestamps)} frames...")
        time.sleep(0.01)
        return [f"{output_dir}/thumb_{int(t):04d}.jpg" for t in timestamps]

    def create_sprite_sheet(self, frame_paths: list[str], output_path: str) -> str:
        print(f"  [Thumbnails] Creating sprite sheet → {Path(output_path).name}")
        return output_path

    def select_best_thumbnail(self, frame_paths: list[str]) -> str:
        """Use scene detection to pick the most visually interesting frame."""
        print(f"  [Thumbnails] Running scene detection to pick best frame...")
        return frame_paths[len(frame_paths) // 2]  # simplified


class CDNUploader:
    """Subsystem 4: Uploads files to a CDN."""

    def __init__(self, bucket: str, cdn_base_url: str) -> None:
        self._bucket = bucket
        self._cdn_base = cdn_base_url

    def upload_file(self, local_path: str, remote_key: str) -> str:
        print(f"  [CDN] Uploading {Path(local_path).name} → {self._bucket}/{remote_key}")
        time.sleep(0.01)
        return f"{self._cdn_base}/{remote_key}"

    def invalidate_cache(self, paths: list[str]) -> None:
        print(f"  [CDN] Cache invalidated for {len(paths)} paths")

    def set_public_acl(self, remote_key: str) -> None:
        print(f"  [CDN] Set public-read ACL on {remote_key}")


class NotificationService:
    """Subsystem 5: Sends processing completion events."""

    def send_webhook(self, url: str, payload: dict[str, Any]) -> None:
        print(f"  [Notify] Webhook → {url}: {list(payload.keys())}")

    def publish_event(self, topic: str, event: dict[str, Any]) -> None:
        print(f"  [Notify] Published event '{event.get('type')}' to {topic}")


@dataclass
class ProcessingJob:
    job_id: str
    input_path: str
    output_base_url: str
    metadata: VideoMetadata | None = None
    transcoded_variants: list[dict[str, Any]] = field(default_factory=list)
    thumbnail_url: str = ""
    hls_manifest_url: str = ""
    sprite_sheet_url: str = ""
    error: str | None = None

    @property
    def success(self) -> bool:
        return self.error is None


# ---------------------------------------------------------------------------
# Facade
# ---------------------------------------------------------------------------

class VideoProcessingFacade:
    """Simplified interface to the video processing subsystem.

    Clients call process_video() and get back a ProcessingJob result.
    They don't need to know about MediaProbe, VideoTranscoder, CDN, etc.
    """

    DEFAULT_PROFILES = ["1080p", "720p", "480p"]

    def __init__(
        self,
        cdn_bucket: str = "videos.myapp.com",
        cdn_url: str = "https://cdn.myapp.com",
        webhook_url: str | None = None,
    ) -> None:
        # Subsystems — the facade owns/composes them
        self._probe = MediaProbe()
        self._transcoder = VideoTranscoder()
        self._thumbnailer = ThumbnailGenerator()
        self._cdn = CDNUploader(cdn_bucket, cdn_url)
        self._notifier = NotificationService()
        self._webhook_url = webhook_url

    def process_video(
        self,
        input_path: str,
        video_id: str,
        quality_profiles: list[str] | None = None,
    ) -> ProcessingJob:
        """Single entry point for the entire video processing pipeline."""
        profiles = quality_profiles or self.DEFAULT_PROFILES
        job = ProcessingJob(
            job_id=hashlib.sha256(video_id.encode()).hexdigest()[:12],
            input_path=input_path,
            output_base_url=f"https://cdn.myapp.com/videos/{video_id}",
        )

        print(f"\nProcessing video: {video_id} (job={job.job_id})")
        print("-" * 50)

        try:
            # Step 1: Probe metadata
            probe_data = self._probe.probe_file(input_path)
            job.metadata = self._probe.parse_metadata(probe_data)
            print(f"  Metadata: {job.metadata.width}x{job.metadata.height}, "
                  f"{job.metadata.duration_seconds:.1f}s, {job.metadata.codec}")

            # Step 2: Transcode to multiple quality levels
            variants = []
            for profile in profiles:
                if job.metadata.height < int(profile.rstrip("p")):
                    continue  # skip profiles higher than source
                output_path = f"/tmp/{video_id}_{profile}.mp4"
                result = self._transcoder.transcode(input_path, output_path, profile)
                cdn_url = self._cdn.upload_file(output_path, f"videos/{video_id}/{profile}.mp4")
                self._cdn.set_public_acl(f"videos/{video_id}/{profile}.mp4")
                variants.append({**result, "cdn_url": cdn_url})
            job.transcoded_variants = variants

            # Step 3: Generate HLS manifest
            manifest = self._transcoder.generate_hls_manifest(variants)
            manifest_path = f"/tmp/{video_id}/manifest.m3u8"
            job.hls_manifest_url = self._cdn.upload_file(manifest_path, f"videos/{video_id}/index.m3u8")

            # Step 4: Thumbnails
            duration = job.metadata.duration_seconds
            timestamps = [duration * i / 10 for i in range(1, 10)]
            frames = self._thumbnailer.extract_frames(input_path, timestamps, f"/tmp/{video_id}/thumbs")
            best_frame = self._thumbnailer.select_best_thumbnail(frames)
            sprite = self._thumbnailer.create_sprite_sheet(frames, f"/tmp/{video_id}/sprite.jpg")

            job.thumbnail_url = self._cdn.upload_file(best_frame, f"videos/{video_id}/thumbnail.jpg")
            job.sprite_sheet_url = self._cdn.upload_file(sprite, f"videos/{video_id}/sprite.jpg")

            # Step 5: Notify
            event = {
                "type": "video.processed",
                "video_id": video_id,
                "job_id": job.job_id,
                "hls_url": job.hls_manifest_url,
                "thumbnail_url": job.thumbnail_url,
                "variants": [v["profile"] for v in variants],
            }
            self._notifier.publish_event("video-events", event)
            if self._webhook_url:
                self._notifier.send_webhook(self._webhook_url, event)

        except Exception as e:
            job.error = str(e)
            print(f"  ERROR: {e}")

        return job


if __name__ == "__main__":
    print("=== Facade Pattern: Video Processing Service ===")

    facade = VideoProcessingFacade(
        webhook_url="https://api.myapp.com/webhooks/video",
    )

    # Client code only needs to call one method
    job = facade.process_video(
        input_path="/uploads/raw/user_upload_abc123.mp4",
        video_id="vid-2024-abc123",
    )

    print(f"\n{'=' * 50}")
    print(f"Job complete: {job.job_id}")
    print(f"  Success: {job.success}")
    if job.metadata:
        print(f"  Source: {job.metadata.width}x{job.metadata.height} {job.metadata.codec}")
    print(f"  Variants: {[v['profile'] for v in job.transcoded_variants]}")
    print(f"  HLS: {job.hls_manifest_url}")
    print(f"  Thumbnail: {job.thumbnail_url}")

    # Different video without thumbnails or webhook
    job2 = facade.process_video(
        input_path="/uploads/raw/short_clip.mp4",
        video_id="vid-2024-short",
        quality_profiles=["720p", "480p"],
    )
    print(f"\nJob 2: {job2.job_id}, success={job2.success}")
