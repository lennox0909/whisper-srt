Get-ChildItem "C:\Users\vghuser\Desktop\ToBeUploadToYouTube\Rust 全平台開發指南：影片摘要\*.mp4" | ForEach-Object {
    python mp4_to_srt.py $_.FullName --device cpu --model medium
}


python mp4_to_srt.py "C:\Users\vghuser\Desktop\ToBeUploadToYouTube\Rust 全平台開發指南：影片摘要\01-Rust：效能與安全的完美結合.mp4" --device cpu --model medium



python mp4_to_srt_intel_gpu.py "C:\Users\vghuser\Desktop\ToBeUploadToYouTube\Rust 全平台開發指南：影片摘要\05" --model small