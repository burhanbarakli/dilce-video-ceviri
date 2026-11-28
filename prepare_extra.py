"""UI-triggered model repair; model repositories and executable are fixed."""
import argparse
from prepare_models import install

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('model', choices=['parakeet-v3'])
    parser.add_argument('--backend', choices=['onnx-int8','onnx','mlx'], default='onnx-int8')
    args = parser.parse_args()
    install({'onnx-int8':'cpu','onnx':'cuda','mlx':'mlx'}[args.backend])
    install('translation')
    install('vad')
