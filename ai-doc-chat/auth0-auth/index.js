const lib = require('./lib');
let data;

// Lambda function index.handler - thin wrapper around lib.authenticate
module.exports.handler = async (event, context, callback) => {
    try {

        data = await lib.authenticate(event);
    }
    catch (err) {
        console.log(err);
        return context.fail("Unauthorized");
    }

    if(data.principalId){
        return {"isAuthorized": true, "context": {}}; 
    }
    return {"isAuthorized": false, "context": {}};
};