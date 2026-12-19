# AWS plugin

A live diagram of an AWS region: VPCs, subnets (public and private), EC2 instances with their state
and IPs, load balancers, and arrows for the traffic security groups allow (from the internet, and from
one instance's group to another's, with the ports). Tap an instance for its details and inbound rules.

## Connecting

- **Access key file:** the `accessKeys.csv` you downloaded when creating an access key in the AWS console,
  or a credentials-style file. EdgeDeck keeps it only in its own folder
  (`~/.var/app/io.github.karaborg.EdgeDeck/config/edgedeck/plugins/aws/credentials.json`, readable only by
  you). It's not in exported settings, and Remove EdgeDeck deletes it.
- **Or an AWS CLI profile:** a profile with access keys in `~/.aws/credentials`. Nothing is copied.
- **Role (optional):** a role ARN to switch into with STS `AssumeRole`.
- A PEM file isn't needed: that's an SSH key for logging in to an instance, not for the AWS API.

## Read-only (default) or actions

**Read-only** mode only calls `Describe*` APIs. For this, give EdgeDeck its own IAM user or role with the
AWS managed policy **ReadOnlyAccess**, or this smaller one:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["ec2:Describe*", "elasticloadbalancing:Describe*", "sts:GetCallerIdentity"],
    "Resource": "*"
  }]
}
```

**Allow actions** lets you hold an instance to start, stop, reboot or terminate it (terminate needs an extra
1.5-second hold). Only turn it on with a user that should be able to do that, and only add what you need:

```json
{ "Effect": "Allow", "Action": ["ec2:StartInstances", "ec2:StopInstances", "ec2:RebootInstances", "ec2:TerminateInstances"], "Resource": "*" }
```

Even with actions on, EdgeDeck never creates resources or changes security groups, networks or IAM.

## How it works

The plugin's backend signs requests itself (AWS Signature Version 4, Python standard library), so the
AWS CLI isn't needed. Data refreshes every minute, or with Refresh. **Show a sample diagram** on the
connect screen shows a made-up account first.
