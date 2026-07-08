#!/bin/bash
set -euo pipefail
# LoomRoute Lint: Validate CLAUDE.md files, skills, and file integrity

echo "=== LoomRoute Lint ==="
echo ""

ERRORS=0
WARNINGS=0

# Collect all .md files recursively (excluding .git directory)
ALL_MD_FILES=$(find . -path ./.git -prune -o -name "*.md" -print)

# Validate root CLAUDE.md
echo "Validating root CLAUDE.md..."
if [ -f "./CLAUDE.md" ]; then
    LINES=$(wc -l < "./CLAUDE.md")
    if [ "$LINES" -gt 70 ]; then
        echo "  ERROR: CLAUDE.md exceeds 70 lines ($LINES)"
        ERRORS=$((ERRORS + 1))
    else
        echo "  OK: $LINES lines (limit 70)"
    fi
    
    # Check mandatory sections
    for section in "## Role" "## Guardrails"; do
        if ! grep -q "$section" "./CLAUDE.md"; then
            echo "  ERROR: Missing mandatory section '$section'"
            ERRORS=$((ERRORS + 1))
        fi
    done
    
    # Check references to deleted files
    for deleted in "compliance-protocol.md" "poka-yoke-aci.md"; do
        if grep -q "$deleted" "./CLAUDE.md"; then
            echo "  ERROR: Reference to deleted file '$deleted'"
            ERRORS=$((ERRORS + 1))
        fi
    done
else
    echo "  ERROR: root CLAUDE.md not found"
    ERRORS=$((ERRORS + 1))
fi

echo ""

# Validate environment CLAUDE.md files (dynamically discovered)
echo "Validating environment CLAUDE.md files..."
for env_dir in */; do
    env=${env_dir%/}
    # Skip standard global folders that are not environments
    if [ "$env" = "skills" ] || [ "$env" = "templates" ] || [ "$env" = "archive" ] || [ "$env" = "docs" ] || [ "$env" = "*" ]; then
        continue
    fi
    
    FILE="./$env/CLAUDE.md"
    if [ -f "$FILE" ]; then
        LINES=$(wc -l < "$FILE")
        if [ "$LINES" -gt 70 ]; then
            echo "  ERROR: $env/CLAUDE.md exceeds 70 lines ($LINES)"
            ERRORS=$((ERRORS + 1))
        else
            echo "  OK: $env/CLAUDE.md: $LINES lines"
        fi
    else
        echo "  ERROR: $env/CLAUDE.md not found in environment directory '$env'"
        ERRORS=$((ERRORS + 1))
    fi
done

echo ""

# Validate skill files (global + environment-specific)
echo "Validating skill files..."
for f in $ALL_MD_FILES; do
    if echo "$f" | grep -q "/skills/.*\.md$"; then
        NAME=$(basename "$f")
        LINES=$(wc -l < "$f")
        if [ "$LINES" -gt 60 ]; then
            echo "  WARNING: $f exceeds 60 lines ($LINES)"
            WARNINGS=$((WARNINGS + 1))
        fi
    fi
done

echo ""

# Validate links in CLAUDE.md
echo "Checking skill references in CLAUDE.md..."
if [ -f "./CLAUDE.md" ]; then
    for skill in $(grep -o 'skills/[a-zA-Z0-9_-]*\.md' "./CLAUDE.md" | sort -u); do
        if [ ! -f "./$skill" ]; then
            echo "  ERROR: Reference to non-existent file '$skill'"
            ERRORS=$((ERRORS + 1))
        fi
    done
fi

echo ""

# Check for BOM markers in all text files
echo "Checking for BOM markers..."
for f in $ALL_MD_FILES; do
    if head -c 3 "$f" | grep -q $'\xef\xbb\xbf'; then
        echo "  ERROR: BOM found in '$f'"
        ERRORS=$((ERRORS + 1))
    fi
done

echo ""

# Validate UTF-8 encoding for all text files
echo "Validating UTF-8 encoding..."
for f in $ALL_MD_FILES; do
    if ! file "$f" | grep -qi "utf-8\|ascii"; then
        echo "  ERROR: Non-UTF-8 encoding in '$f'"
        ERRORS=$((ERRORS + 1))
    fi
done

echo ""

# Check for duplicate ## headings in all .md files
echo "Checking for duplicate headings..."
for f in $ALL_MD_FILES; do
    DUPLICATES=$(grep -c "^## " "$f" 2>/dev/null || true)
    UNIQUE=$(grep "^## " "$f" 2>/dev/null | sort -u | wc -l || true)
    if [ "$DUPLICATES" -gt "$UNIQUE" ] 2>/dev/null; then
        echo "  WARNING: Duplicate ## headings in '$f'"
        WARNINGS=$((WARNINGS + 1))
    fi
done

echo ""

# Check for CJK characters in all text files
echo "Checking for CJK characters..."
for f in $ALL_MD_FILES; do
    if grep -qP '[\x{4e00}-\x{9fff}]' "$f" 2>/dev/null; then
        echo "  WARNING: CJK characters found in '$f'"
        WARNINGS=$((WARNINGS + 1))
    fi
done

echo ""

# Check line ending consistency in all text files
echo "Checking line ending consistency..."
for f in $ALL_MD_FILES; do
    HAS_CRLF=$(grep -c $'\r' "$f" 2>/dev/null || true)
    HAS_LF=$(grep -c $'\n' "$f" 2>/dev/null || true)
    if [ "$HAS_CRLF" -gt 0 ] && [ "$HAS_LF" -gt "$HAS_CRLF" ] 2>/dev/null; then
        echo "  WARNING: Mixed line endings in '$f'"
        WARNINGS=$((WARNINGS + 1))
    fi
done

echo ""

# Result summary
if [ $ERRORS -eq 0 ] && [ $WARNINGS -eq 0 ]; then
    echo "=== Lint clean! No errors or warnings found. ==="
elif [ $ERRORS -eq 0 ]; then
    echo "=== Lint passed with $WARNINGS warning(s). No errors found. ==="
else
    echo "=== Total errors: $ERRORS, warnings: $WARNINGS ==="
    exit 1
fi
