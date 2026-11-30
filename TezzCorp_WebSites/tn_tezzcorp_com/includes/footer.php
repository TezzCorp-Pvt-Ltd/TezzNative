<?php
// includes/footer.php - Footer component for TezzNative portal
require_once __DIR__ . '/i18n.php';
?>
<footer class="main-footer">
  <div class="footer-container">
    <div class="footer-grid">
      <!-- Col 1: Brand & Bio -->
      <div class="footer-brand-col">
        <div class="footer-brand">
          <div class="logo-symbol small" style="display: flex; align-items: center; justify-content: center; width: 32px; height: 32px; border-radius: 8px; overflow: hidden; background: radial-gradient(circle at 30% 25%, #1e293b 0%, #0b1329 60%, #030712 100%); border: 1px solid rgba(56, 189, 248, 0.45); box-shadow: 0 4px 12px rgba(2, 6, 23, 0.28), inset 0 1px 1px rgba(255, 255, 255, 0.18); padding: 2px;">
            <img src="/assets/tezznative-icon.png?v=2.0.6" alt="TezzNative Official Logo" style="width: 100%; height: 100%; object-fit: contain;" />
          </div>
          <span class="footer-brand-name">TezzNative</span>
        </div>
        <p class="footer-bio">
          <?= __('footer_bio', 'Ultra-fast native AI, tensor arithmetic, and systems programming language founded on <strong>18 Oct 2022</strong> by <strong>Rohit Pathak</strong> at <strong>TEZZCORP PRIVATE LIMITED</strong>. Featuring zero runtime GC pauses, standalone PE/ELF binaries, first-class async/await concurrency, and native GGUF LLM inference.') ?>
        </p>
        <div class="footer-badges">
          <span class="f-badge">Founded Oct 2022</span>
          <span class="f-badge">Zero-GC Pauses</span>
          <span class="f-badge">Native Language Server</span>
          <span class="f-badge">v1.0.0 Production</span>
        </div>
      </div>

      <!-- Col 2: Documentation -->
      <div class="footer-links-col">
        <h4 class="footer-heading">Documentation</h4>
        <ul class="footer-links">
          <li><a href="/docs/">Getting Started</a></li>
          <li><a href="/docs/language">Language Reference</a></li>
          <li><a href="/docs/lsp">Language Server (LSP)</a></li>
          <li><a href="/frameworks/">Framework Ecosystem</a></li>
          <li><a href="/about/">About TezzNative</a></li>
          <li><a href="/docs/sdk">SDK Reference</a></li>
        </ul>
      </div>

      <!-- Col 3: Standard Libraries -->
      <div class="footer-links-col">
        <h4 class="footer-heading">Standard Packages</h4>
        <ul class="footer-links">
          <li><a href="/packages"><code>gui</code> (High-Performance GUI)</a></li>
          <li><a href="/packages"><code>tensor</code> (Tensors &amp; Matrix)</a></li>
          <li><a href="/packages"><code>llm_core</code> (LLM Engine)</a></li>
          <li><a href="/packages"><code>net</code> (Async HTTP)</a></li>
          <li><a href="/packages"><code>task</code> (Async/Await Runtime)</a></li>
          <li><a href="/packages">Explore all 67+ packages &rarr;</a></li>
        </ul>
      </div>

      <!-- Col 4: Community & Download -->
      <div class="footer-links-col">
        <h4 class="footer-heading">Community &amp; Downloads</h4>
        <ul class="footer-links">
          <li><a href="/packages">Package Registry</a></li>
          <li><a href="/download/install.ps1">PowerShell Installer (.ps1)</a></li>
          <li><a href="/download/install.sh">Bash Installer (.sh)</a></li>
          <li><a href="/download/tezznative-x64.msi">Windows MSI Package</a></li>
          <li><a href="/download/">SDK &amp; All Builds</a></li>
          <li><a href="/community">Developer Forum</a></li>
          <li><a href="https://github.com/TezzCorp-Pvt-Ltd/TezzNative" target="_blank" rel="noopener">GitHub Repository</a></li>
          <li><a href="https://tezzcorp.com" target="_blank" rel="noopener">TEZZCORP PRIVATE LIMITED</a></li>
        </ul>
      </div>
    </div>

    <?php
    $team_members = [];
    try {
        if (function_exists('tn_pdo')) {
            $pdo = tn_pdo();
            $team_members = $pdo->query("SELECT * FROM tn_team_members WHERE is_active = 1 ORDER BY display_order ASC, id ASC")->fetchAll(PDO::FETCH_ASSOC);
        }
    } catch (Throwable $e) {}

    if (empty($team_members)) {
        $team_members = [
            ['name' => 'Rohit Pathak', 'role' => 'Creator & Lead Architect', 'since_text' => 'Since 18 Oct 2022 • TezzNative v0.1 → v1.0.0', 'avatar_url' => '/uploads/avatars/admin_1794580166_114ae9432f3e.jpg', 'initials' => 'RP', 'avatar_gradient' => 'linear-gradient(135deg, #00d2ff, #0284c7)'],
            ['name' => 'Vikash Sharma', 'role' => 'UI & UX Designer', 'since_text' => 'Since 01 Jan 2025', 'avatar_url' => null, 'initials' => 'VS', 'avatar_gradient' => 'linear-gradient(135deg, #0284c7, #0ea5e9)'],
            ['name' => 'Suman Mandal', 'role' => 'Runtime & SDK Engineer', 'since_text' => 'Since 21 Sep 2026 • Native Runtime', 'avatar_url' => null, 'initials' => 'SM', 'avatar_gradient' => 'linear-gradient(135deg, #7c3aed, #a855f7)'],
        ];
    }
    ?>
    <!-- Active Core Development Team -->
    <div style="border-top: 1px solid var(--border-subtle); padding-top: 28px; margin-bottom: 24px;">
      <h4 style="font-size: 0.78rem; font-weight: 700; text-transform: uppercase; letter-spacing: 1px; color: var(--text-tertiary); margin-bottom: 18px;">Active Core Development Team</h4>
      <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px;">
        <?php foreach ($team_members as $tm): ?>
        <div class="team-card" style="padding: 16px 18px; gap: 4px;">
          <?php if (!empty($tm['avatar_url'])): ?>
            <div class="team-avatar" style="width: 42px; height: 42px; overflow: hidden; border-radius: 50%; padding: 0; margin-bottom: 6px; border: 1.5px solid rgba(56, 189, 248, 0.45);">
              <img src="<?= htmlspecialchars($tm['avatar_url']) ?>" alt="<?= htmlspecialchars($tm['name']) ?>" style="width: 100%; height: 100%; object-fit: cover; display: block;">
            </div>
          <?php else: ?>
            <div class="team-avatar" style="width: 42px; height: 42px; font-size: 1rem; background: <?= htmlspecialchars($tm['avatar_gradient'] ?: 'linear-gradient(135deg, #00d2ff, #0284c7)') ?>; margin-bottom: 6px;">
              <?= htmlspecialchars($tm['initials'] ?: strtoupper(substr($tm['name'], 0, 2))) ?>
            </div>
          <?php endif; ?>
          <div class="team-name" style="font-size: 0.98rem;"><?= htmlspecialchars($tm['name']) ?></div>
          <div class="team-role"><?= htmlspecialchars($tm['role']) ?></div>
          <div class="team-since"><?= htmlspecialchars($tm['since_text']) ?></div>
        </div>
        <?php endforeach; ?>
      </div>
    </div>

    <!-- Bottom Copyright & Status -->
    <div class="footer-bottom">
      <div class="footer-copy">
        &copy; <?= date('Y') ?> <strong>TEZZCORP PRIVATE LIMITED</strong> &mdash; <?= __('footer_copyright', 'TezzNative, founded <strong>18 Oct 2022</strong> by <strong>Rohit Pathak</strong>. All rights reserved.') ?>
      </div>
      <div class="footer-status">
        <span class="status-indicator" style="background: #10b981; box-shadow: 0 0 8px #10b981;"></span>
        <span><?= __('footer_operational', 'TezzNative v1.0.0 Production Operational') ?></span>
      </div>
    </div>
  </div>
</footer>

</div> <!-- .site-wrapper -->

<!-- Scripts -->
<script src="/assets/app.js?v=1.0.0"></script>
</body>
</html>
