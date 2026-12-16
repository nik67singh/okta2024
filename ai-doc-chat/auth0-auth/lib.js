require('dotenv').config({ silent: true });

const jwksClient = require('jwks-rsa');
const jwt = require('jsonwebtoken');
const util = require('util');

const ipRangeCheck = require("ip-range-check");



const getPolicyDocument = (effect, resource) => {
    const policyDocument = {
        Version: '2012-10-17', // default version
        Statement: [{
            Action: 'execute-api:Invoke', // default action
            Effect: effect,
            Resource: resource,
        }]
    };
    return policyDocument;
}

const validateIP = (params) => {
    const ipRange = process.env.IP_RANGE ? JSON.parse(process.env.IP_RANGE) : [];
    const ipAddress =  params["requestContext"]["http"]["sourceIp"]

    let validIp = false;
    for (const range of ipRange) {
        if (ipRangeCheck(ipAddress, range)) {
          validIp = true;
          break;
        }
    }
    return validIp;
}



// extract and return the Bearer Token from the Lambda event parameters
const getToken = (params) => {

    const tokenString = params.headers.authorization;
    if (!tokenString) {
        throw new Error('Expected "headers.authorization" parameter to be set');
    }

    const match = tokenString.match(/^Bearer (.*)$/);
    if (!match || match.length < 2) {
        throw new Error(`Invalid Authorization token - ${tokenString} does not match "Bearer .*"`);
    }
    return match[1];
}

const jwtOptions = {
    audience: process.env.AUDIENCE,
    issuer: process.env.TOKEN_ISSUER
};

module.exports.authenticate = async (params) => {
    if(!validateIP(params)){
        throw new Error('invalid IP')
    }
    const token = getToken(params);
    const decoded = jwt.decode(token, { complete: true });
    if (!decoded || !decoded.header || !decoded.header.kid) {
        throw new Error('invalid token');
    }

    const getSigningKey = util.promisify(client.getSigningKey);
    return getSigningKey(decoded.header.kid)
        .then((key) => {
            const signingKey = key.publicKey || key.rsaPublicKey;
            return jwt.verify(token, signingKey, jwtOptions);
        })
        .then((decoded)=> ({
            principalId: decoded.sub,
            policyDocument: getPolicyDocument('Allow', params.routeArn),
            context: {scope: decoded.scope},
        }));
}

const client = jwksClient({
    cache: true,
    rateLimit: true,
    jwksRequestsPerMinute: 10, // Default value
    jwksUri: process.env.JWKS_URI
});