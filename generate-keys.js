const { generateKeyPairSync } = require('crypto');

const { privateKey, publicKey } = generateKeyPairSync('rsa', {
  modulusLength: 2048,
});

console.log(privateKey.export({
  type: 'pkcs1',
  format: 'pem',
}));

console.log(publicKey.export({
  type: 'spki',
  format: 'pem',
}));