class ArchivistHarness < Formula
  desc "Evidence-first AI genealogy CLI and local stdio MCP server"
  homepage "https://github.com/raydeoliveira/archivist-harness"
  url "https://github.com/raydeoliveira/archivist-harness/releases/download/v0.1.1/archivist-harness-0.1.1.zip"
  sha256 "283f44322a93a4ec753be7dae15f41e75f29fa3709455e63c25e29985c2f1be3"
  version "0.1.1"
  license "MIT"

  depends_on "python@3.12"

  def install
    libexec.install "archivist_harness", "tools", "config", "docs", "prompts"
    doc.install "README.md", "LICENSE", "SECURITY.md", "CHANGELOG.md", "SKILL.md", "llms.txt"
    (bin/"archivist").write <<~EOS
      #!/bin/bash
      exec "#{Formula["python@3.12"].opt_bin}/python3" -B -c "import sys; sys.path.insert(0, '#{libexec}'); from archivist_harness.cli import main; raise SystemExit(main())" "$@"
    EOS
    (bin/"archivist-mcp").write <<~EOS
      #!/bin/bash
      exec "#{Formula["python@3.12"].opt_bin}/python3" -B "#{libexec}/tools/archivist_mcp.py" "$@"
    EOS
    chmod 0755, bin/"archivist"
    chmod 0755, bin/"archivist-mcp"
  end

  test do
    describe_json = shell_output("#{bin}/archivist --describe --json")
    assert_match "\"name\": \"archivist-harness\"", describe_json
    trap_out = shell_output("#{bin}/archivist traps MMV07")
    assert_match "MMV05", trap_out
  end
end
