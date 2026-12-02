#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..");
const MANIFEST_PATH = path.join(REPO_ROOT, "upstream-skills.json");
const LOCK_PATH = path.join(REPO_ROOT, "upstream-lock.json");

function parseArgs(argv) {
  const opts = {
    check: false,
    force: false,
    prune: true,
    summaryFile: null,
  };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "--check") {
      opts.check = true;
    } else if (arg === "--force") {
      opts.force = true;
    } else if (arg === "--no-prune") {
      opts.prune = false;
    } else if (arg === "--summary-file") {
      const next = argv[i + 1];
      if (!next) {
        throw new Error("--summary-file requires a path argument");
      }
      opts.summaryFile = path.resolve(next);
      i += 1;
    } else if (arg === "--help" || arg === "-h") {
      console.log(
        [
          "Usage: node scripts/sync-upstream.mjs [options]",
          "",
          "Options:",
          "  --check               Dry run: inspect upstream changes without modifying files",
          "  --force               Allow overwriting an existing unmanaged target directory",
          "  --no-prune            Do not remove directories dropped from upstream-skills.json",
          "  --summary-file <path> Write a Markdown summary of changes to <path>",
        ].join("\n"),
      );
      process.exit(0);
    } else {
      throw new Error(`Unknown argument: ${arg}`);
    }
  }
  return opts;
}

function normalizeRelPosix(input, label) {
  if (typeof input !== "string" || input.trim() === "") {
    throw new Error(`${label} must be a non-empty string`);
  }
  const normalized = input.replace(/\\/g, "/").replace(/\/+$/, "");
  if (
    normalized.startsWith("/") ||
    normalized === "." ||
    normalized.split("/").includes("..")
  ) {
    throw new Error(`Unsafe relative path for ${label}: ${input}`);
  }
  return normalized;
}

function resolveInsideRepo(relPosix) {
  const abs = path.resolve(REPO_ROOT, relPosix);
  const rel = path.relative(REPO_ROOT, abs);
  if (rel === "" || rel.startsWith("..") || path.isAbsolute(rel)) {
    throw new Error(`Target path escapes repository root: ${relPosix}`);
  }
  if (rel === ".git" || rel.startsWith(`.git${path.sep}`)) {
    throw new Error(`Target path cannot touch .git: ${relPosix}`);
  }
  return abs;
}

function repoToCloneUrl(repo) {
  if (/^https?:\/\//i.test(repo) || repo.startsWith("git@")) {
    return repo;
  }
  if (/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repo)) {
    return `https://github.com/${repo}.git`;
  }
  throw new Error(`Invalid repo identifier: ${repo}`);
}

function repoWebUrl(repo) {
  if (/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repo)) {
    return `https://github.com/${repo}`;
  }
  return repo.replace(/\.git$/, "");
}

function runGit(args, cwd) {
  return execFileSync("git", args, {
    cwd,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  }).trim();
}

function loadManifest() {
  if (!fs.existsSync(MANIFEST_PATH)) {
    throw new Error(`Manifest not found: ${MANIFEST_PATH}`);
  }
  const manifest = JSON.parse(fs.readFileSync(MANIFEST_PATH, "utf8"));
  if (!Array.isArray(manifest.sources)) {
    throw new Error("upstream-skills.json must contain a 'sources' array");
  }

  const seenTargets = new Set();
  const sources = manifest.sources.map((src, idx) => {
    if (!src || typeof src.repo !== "string" || !src.repo.trim()) {
      throw new Error(`sources[${idx}].repo is required`);
    }
    const ref = typeof src.ref === "string" && src.ref.trim() ? src.ref.trim() : "main";
    if (!Array.isArray(src.skills) || src.skills.length === 0) {
      throw new Error(`sources[${idx}] (${src.repo}) must declare at least one skill`);
    }
    const skills = src.skills.map((entry, sIdx) => {
      const from = normalizeRelPosix(entry.from, `sources[${idx}].skills[${sIdx}].from`);
      const to = normalizeRelPosix(entry.to, `sources[${idx}].skills[${sIdx}].to`);
      if (seenTargets.has(to)) {
        throw new Error(`Duplicate target path in upstream-skills.json: ${to}`);
      }
      seenTargets.add(to);
      return { from, to };
    });
    return {
      repo: src.repo.trim(),
      ref,
      license: typeof src.license === "string" ? src.license.trim() : undefined,
      skills,
    };
  });

  return { sources, allTargets: seenTargets };
}

function loadLock() {
  if (!fs.existsSync(LOCK_PATH)) {
    return { version: 1, skills: {} };
  }
  const data = JSON.parse(fs.readFileSync(LOCK_PATH, "utf8"));
  return {
    version: 1,
    skills: data && typeof data.skills === "object" && data.skills !== null ? data.skills : {},
  };
}

function collectFiles(rootDir, prefix = "") {
  const result = new Map();
  const entries = fs.readdirSync(rootDir, { withFileTypes: true });
  entries.sort((a, b) => a.name.localeCompare(b.name));
  for (const entry of entries) {
    if (entry.name === ".git") continue;
    const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
    const full = path.join(rootDir, entry.name);
    if (entry.isDirectory()) {
      for (const [k, v] of collectFiles(full, rel)) {
        result.set(k, v);
      }
    } else if (entry.isFile() || entry.isSymbolicLink()) {
      result.set(rel, full);
    }
  }
  return result;
}

function dirsEqual(dirA, dirB) {
  if (!fs.existsSync(dirA) || !fs.existsSync(dirB)) {
    return false;
  }
  const filesA = collectFiles(dirA);
  const filesB = collectFiles(dirB);
  if (filesA.size !== filesB.size) {
    return false;
  }
  for (const [rel, fullA] of filesA) {
    const fullB = filesB.get(rel);
    if (!fullB) return false;
    const bufA = fs.readFileSync(fullA);
    const bufB = fs.readFileSync(fullB);
    if (!bufA.equals(bufB)) return false;
  }
  return true;
}

function copyDirClean(srcDir, dstDir) {
  fs.rmSync(dstDir, { recursive: true, force: true });
  fs.mkdirSync(path.dirname(dstDir), { recursive: true });
  fs.cpSync(srcDir, dstDir, {
    recursive: true,
    filter: (src) => path.basename(src) !== ".git",
  });
}

function buildSummary(changes) {
  const lines = ["## Upstream Skills Sync", ""];
  if (
    changes.added.length === 0 &&
    changes.updated.length === 0 &&
    changes.removed.length === 0
  ) {
    lines.push("All upstream skills are already up to date.");
    return `${lines.join("\n")}\n`;
  }

  const formatItem = (item) => {
    const base = repoWebUrl(item.repo);
    const shortSha = item.commit.slice(0, 7);
    const commitLink = `[\`${shortSha}\`](${base}/commit/${item.commit})`;
    if (item.prevCommit && item.prevCommit !== item.commit) {
      const prevShort = item.prevCommit.slice(0, 7);
      const compareLink = `[\`${prevShort}...${shortSha}\`](${base}/compare/${item.prevCommit}...${item.commit})`;
      return `- \`${item.to}\` ← \`${item.repo}:${item.from}\` (${compareLink})`;
    }
    return `- \`${item.to}\` ← \`${item.repo}:${item.from}\` (${commitLink})`;
  };

  if (changes.added.length > 0) {
    lines.push(`### Added (${changes.added.length})`, "");
    for (const item of changes.added) lines.push(formatItem(item));
    lines.push("");
  }
  if (changes.updated.length > 0) {
    lines.push(`### Updated (${changes.updated.length})`, "");
    for (const item of changes.updated) lines.push(formatItem(item));
    lines.push("");
  }
  if (changes.removed.length > 0) {
    lines.push(`### Removed (${changes.removed.length})`, "");
    for (const item of changes.removed) {
      lines.push(`- \`${item.to}\` (was \`${item.repo}:${item.from}\`)`);
    }
    lines.push("");
  }

  return `${lines.join("\n")}\n`;
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  const { sources, allTargets } = loadManifest();
  const prevLock = loadLock();
  const nextSkillsLock = {};

  const changes = {
    added: [],
    updated: [],
    removed: [],
    unchanged: [],
  };

  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "sync-upstream-skills-"));
  try {
    for (let i = 0; i < sources.length; i += 1) {
      const source = sources[i];
      const cloneUrl = repoToCloneUrl(source.repo);
      const workDir = path.join(tmpRoot, `src-${i}`);
      const sparsePaths = [...new Set(source.skills.map((s) => s.from))];

      console.log(`Fetching ${source.repo}@${source.ref} (${sparsePaths.length} skill(s))...`);
      runGit(
        [
          "clone",
          "--depth=1",
          "--filter=blob:none",
          "--no-checkout",
          "-c",
          "core.autocrlf=false",
          "-c",
          "core.eol=lf",
          "--branch",
          source.ref,
          cloneUrl,
          workDir,
        ],
        REPO_ROOT,
      );
      runGit(["sparse-checkout", "init", "--cone"], workDir);
      runGit(["sparse-checkout", "set", "--", ...sparsePaths], workDir);
      runGit(["checkout"], workDir);

      const headCommit = runGit(["rev-parse", "HEAD"], workDir);

      for (const skill of source.skills) {
        const srcAbs = path.join(workDir, skill.from);
        if (!fs.existsSync(srcAbs) || !fs.statSync(srcAbs).isDirectory()) {
          throw new Error(
            `Upstream path not found in ${source.repo}@${source.ref}: ${skill.from}`,
          );
        }
        const treeSha = runGit(["rev-parse", `HEAD:${skill.from}`], workDir);
        const dstAbs = resolveInsideRepo(skill.to);
        const prevEntry = prevLock.skills[skill.to];
        const dstExists = fs.existsSync(dstAbs);

        if (dstExists && !prevEntry && !opts.force) {
          throw new Error(
            `Refusing to overwrite unmanaged directory '${skill.to}'. Re-run with --force if this is intentional.`,
          );
        }

        const isSameContent = dstExists && dirsEqual(srcAbs, dstAbs);
        const isSameMeta =
          prevEntry &&
          prevEntry.repo === source.repo &&
          prevEntry.ref === source.ref &&
          prevEntry.from === skill.from &&
          prevEntry.treeSha === treeSha;

        if (isSameContent && isSameMeta) {
          nextSkillsLock[skill.to] = prevEntry;
          changes.unchanged.push({ ...skill, repo: source.repo, commit: prevEntry.commit });
          continue;
        }

        const entry = {
          repo: source.repo,
          ref: source.ref,
          from: skill.from,
          commit: headCommit,
          treeSha,
        };
        if (source.license) {
          entry.license = source.license;
        }
        nextSkillsLock[skill.to] = entry;

        if (!opts.check) {
          copyDirClean(srcAbs, dstAbs);
        }

        if (!prevEntry && !dstExists) {
          changes.added.push({ ...entry, to: skill.to });
        } else {
          changes.updated.push({
            ...entry,
            to: skill.to,
            prevCommit: prevEntry?.commit,
          });
        }
      }
    }

    // Prune directories that were previously managed in lockfile but removed from manifest
    for (const [prevTo, prevEntry] of Object.entries(prevLock.skills)) {
      if (allTargets.has(prevTo)) continue;
      if (opts.prune) {
        const dstAbs = resolveInsideRepo(prevTo);
        if (!opts.check && fs.existsSync(dstAbs)) {
          fs.rmSync(dstAbs, { recursive: true, force: true });
        }
        changes.removed.push({ ...prevEntry, to: prevTo });
      } else {
        nextSkillsLock[prevTo] = prevEntry;
      }
    }

    const sortedSkills = {};
    for (const key of Object.keys(nextSkillsLock).sort((a, b) => a.localeCompare(b))) {
      sortedSkills[key] = nextSkillsLock[key];
    }

    const hasChanges =
      changes.added.length > 0 ||
      changes.updated.length > 0 ||
      changes.removed.length > 0 ||
      !fs.existsSync(LOCK_PATH);

    if (!opts.check && hasChanges) {
      const nextLock = {
        version: 1,
        skills: sortedSkills,
      };
      fs.writeFileSync(LOCK_PATH, `${JSON.stringify(nextLock, null, 2)}\n`, "utf8");
    }

    const summary = buildSummary(changes);
    console.log("");
    console.log(summary.trim());
    if (opts.check) {
      console.log("\n(dry run via --check; no files were modified)");
    }

    if (opts.summaryFile) {
      fs.mkdirSync(path.dirname(opts.summaryFile), { recursive: true });
      fs.writeFileSync(opts.summaryFile, summary, "utf8");
    }
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
}

try {
  main();
} catch (err) {
  console.error(`Error: ${err instanceof Error ? err.message : String(err)}`);
  process.exit(1);
}
