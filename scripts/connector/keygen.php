<?php

// Run offline. Never place the output in the repository or on the SaaS server.
if ($argc !== 2 || ! extension_loaded('sodium')) {
    fwrite(STDERR, "Usage: php keygen.php /offline/secure/private-key\n");
    exit(1);
}
if (preg_match('#\A(/|[A-Za-z]:[\\\\/])#', $argv[1]) !== 1) {
    fwrite(STDERR, "Use an absolute path outside the repository.\n");
    exit(1);
}
$repoRoot = realpath(__DIR__.'/../..');
$start = realpath(dirname($argv[1]));
if ($start === false) {
    fwrite(STDERR, "The target folder does not exist.\n");
    exit(1);
}
for ($dir = $start; $dir !== false; $dir = dirname($dir) === $dir ? false : dirname($dir)) {
    if (($repoRoot !== false && $dir === $repoRoot) || file_exists($dir.DIRECTORY_SEPARATOR.'.git')) {
        fwrite(STDERR, "Refusing a path inside a Git work tree or this repository.\n");
        exit(1);
    }
}
umask(0077);
$file = fopen($argv[1], 'x');
if (! $file) {
    exit(1);
}
$pair = sodium_crypto_sign_keypair();
fwrite($file, base64_encode(sodium_crypto_sign_secretkey($pair))."\n");
fclose($file);
echo base64_encode(sodium_crypto_sign_publickey($pair))."\n";
sodium_memzero($pair);
