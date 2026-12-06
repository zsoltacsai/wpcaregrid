<?php

// Run offline. Never place the output in the repository or on the SaaS server.
if ($argc !== 2 || ! extension_loaded('sodium')) {
    fwrite(STDERR, "Usage: php keygen.php /offline/secure/private-key\n");
    exit(1);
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
