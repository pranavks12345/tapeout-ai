module counter(
    input clk,
    output reg [7:0] count
);
    always @(posedge clk)
        count <= count + 1;
endmodule

module top(
    input clk,
    output [7:0] data
);
    counter my_counter(  // FIXED: Correct module name
        .clk(clk),
        .count(data)
    );
endmodule
