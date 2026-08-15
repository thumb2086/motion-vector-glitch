"""
Infinite Storage Glitch - Motion Vector Edition

利用方塊的運動向量編碼資料到影片中。
"""

import sys
import argparse
from pathlib import Path

from ultra_codec import encode_file, decode_file


def main():
    """主程式"""
    parser = argparse.ArgumentParser(
        description="Infinite Storage Glitch - Motion Vector Edition",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Encode a file to video
  python main.py encode secret.txt -o secret.mp4
  
  # Decode video back to file
  python main.py decode secret.mp4 -o ./output
  
  # Encode with custom settings
  python main.py encode data.bin -o data.mp4 --block-size 16 --movement 4 --fps 30
        """
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Command to execute")
    
    # ── Encode 命令 ──────────────────────────────────────────────
    encode_parser = subparsers.add_parser("encode", help="Encode file to video")
    encode_parser.add_argument("input", help="Input file path")
    encode_parser.add_argument("-o", "--output", required=True, help="Output video path")
    encode_parser.add_argument("--block-size", type=int, default=16, help="Block size (pixels)")
    encode_parser.add_argument("--movement", type=int, default=4, help="Movement delta (pixels)")
    encode_parser.add_argument("--grid-spacing", type=int, default=32, help="Grid spacing (pixels)")
    encode_parser.add_argument("--fps", type=int, default=30, help="Video FPS")
    encode_parser.add_argument("--keyframe-interval", type=int, default=30, help="Keyframe interval")
    encode_parser.add_argument("--no-compress", action="store_true", help="Disable compression")
    encode_parser.add_argument("--no-rs", action="store_true", help="Disable Reed-Solomon ECC")
    encode_parser.add_argument("-q", "--quiet", action="store_true", help="Quiet mode")
    
    # ── Decode 命令 ──────────────────────────────────────────────
    decode_parser = subparsers.add_parser("decode", help="Decode video to file")
    decode_parser.add_argument("input", help="Input video path")
    decode_parser.add_argument("-o", "--output", required=True, help="Output directory or file")
    decode_parser.add_argument("--block-size", type=int, default=16, help="Block size (pixels)")
    decode_parser.add_argument("--movement", type=int, default=4, help="Movement delta (pixels)")
    decode_parser.add_argument("--grid-spacing", type=int, default=32, help="Grid spacing (pixels)")
    decode_parser.add_argument("--keyframe-interval", type=int, default=30, help="Keyframe interval")
    decode_parser.add_argument("--no-decompress", action="store_true", help="Disable decompression")
    decode_parser.add_argument("--no-rs", action="store_true", help="Disable Reed-Solomon ECC")
    decode_parser.add_argument("-q", "--quiet", action="store_true", help="Quiet mode")
    
    # ── Info 命令 ────────────────────────────────────────────────
    info_parser = subparsers.add_parser("info", help="Show video info")
    info_parser.add_argument("input", help="Input video path")
    
    args = parser.parse_args()
    
    if args.command is None:
        parser.print_help()
        return 1
    
    try:
        if args.command == "encode":
            # 編碼 (Ultra Fast Codec - 372 MB/s)
            stats = encode_file(
                input_path=args.input,
                output_path=args.output,
                width=1920,
                height=1080,
                fps=args.fps,
                crf=28,
                use_nvenc=True,
                verbose=not args.quiet
            )

            if not args.quiet:
                print(f"\nEncoded: {args.output}")

            if args.quiet:
                print(f"Encoded: {args.output}")
                print(f"Size: {stats['video_size'] / 1024 / 1024:.2f} MB")

            return 0

        elif args.command == "decode":
            # 解碼 (Ultra Fast Codec)
            output = Path(args.output)
            # ultra_codec 需要完整檔案路徑; 若指定的是資料夾則給預設檔名
            decoded_path = output if output.suffix else (output / "decoded_output.bin")
            if not decoded_path.parent.exists():
                decoded_path.parent.mkdir(parents=True, exist_ok=True)

            stats = decode_file(
                video_path=args.input,
                output_path=str(decoded_path),
                verbose=not args.quiet
            )

            if not args.quiet:
                print(f"\nDecoded: {decoded_path}")

            if args.quiet:
                print(f"Decoded: {decoded_path}")
                print(f"Size: {stats['output_size']} bytes")

            return 0
        
        elif args.command == "info":
            # 顯示影片資訊
            import cv2
            cap = cv2.VideoCapture(args.input)
            if not cap.isOpened():
                print(f"Error: Cannot open video: {args.input}")
                return 1
            
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = cap.get(cv2.CAP_PROP_FPS)
            frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            codec = int(cap.get(cv2.CAP_PROP_FOURCC))
            
            cap.release()
            
            # 解碼 codec
            codec_str = "".join([chr((codec >> 8 * i) & 0xFF) for i in range(4)])
            
            print(f"Video: {args.input}")
            print(f"  Resolution: {width}x{height}")
            print(f"  FPS: {fps:.2f}")
            print(f"  Frames: {frames}")
            print(f"  Duration: {frames / fps:.1f}s")
            print(f"  Codec: {codec_str}")
            
            return 0
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
