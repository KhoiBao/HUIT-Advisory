{
  description = "Flask Chatbot RAG";
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };
  outputs = { self, nixpkgs, flake-utils }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        pkgs = nixpkgs.legacyPackages.${system};
        python = pkgs.python312;
      in
      {
        devShells.default = pkgs.mkShell {
          buildInputs = [
            python
            pkgs.python312Packages.pip
            pkgs.python312Packages.virtualenv
            pkgs.docker
            pkgs.k6
            pkgs.stdenv.cc.cc.lib
            pkgs.zlib
            pkgs.libffi
            pkgs.openssl
          ];
          shellHook = ''
            echo "Python env ready: $(python --version)"

            # Tạo venv nếu chưa có
            if [ ! -d ".venv" ]; then
              echo "Creating virtualenv..."
              python -m venv .venv
            fi

            source .venv/bin/activate

            requirements_hash=$(sha256sum requirements.txt | awk '{print $1}')
            installed_hash_file=".venv/.requirements.sha256"
            installed_hash=""
            if [ -f "$installed_hash_file" ]; then
              installed_hash=$(cat "$installed_hash_file")
            fi

            # Cài requirements khi lần đầu hoặc khi requirements.txt thay đổi
            if [ ! -f ".venv/.installed" ] || [ "$requirements_hash" != "$installed_hash" ]; then
              echo "Installing requirements..."
              pip install -r requirements.txt && touch .venv/.installed && printf '%s' "$requirements_hash" > "$installed_hash_file"
            fi

            export LD_LIBRARY_PATH=${pkgs.stdenv.cc.cc.lib}/lib:${pkgs.zlib}/lib:$LD_LIBRARY_PATH
          '';
        };
      });
}
